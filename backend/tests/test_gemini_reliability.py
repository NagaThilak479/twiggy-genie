"""Targeted reliability tests for Gemini retry, backoff, Retry-After, mutating-tool guard, and eval attribution."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import MagicMock

import httpx
import pytest

from app.agent import llm_provider
from app.agent.llm_provider import (
    GEMINI_MAX_BACKOFF_SECONDS,
    GEMINI_MAX_RETRIES,
    LLMProviderError,
    _compute_gemini_backoff,
    _gemini_post_with_retry,
    _parse_retry_after,
    call_configured_llm,
)
from app.config import get_settings


def _mock_response(status_code: int, json_body: dict | None = None, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        json=json_body if json_body is not None else {},
        headers=headers or {},
        request=httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"),
    )


def test_parse_retry_after_and_bounded_backoff():
    assert _parse_retry_after("5") == 5.0
    assert _parse_retry_after("2.5") == 2.5
    assert _parse_retry_after("999") == GEMINI_MAX_BACKOFF_SECONDS
    assert _parse_retry_after("invalid") is None
    assert _parse_retry_after(None) is None

    future_dt = datetime.now(timezone.utc) + timedelta(seconds=6)
    parsed = _parse_retry_after(format_datetime(future_dt))
    assert parsed is not None and 2.0 <= parsed <= 7.0

    # Honors Retry-After header when present
    assert _compute_gemini_backoff(0, "3") == 3.0
    # Bounded exponential backoff with jitter stays within cap
    for attempt in range(8):
        delay = _compute_gemini_backoff(attempt, None)
        assert 0.0 < delay <= GEMINI_MAX_BACKOFF_SECONDS


def test_gemini_retries_429_and_503_with_retry_after_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm_provider.time, "sleep", lambda s: sleeps.append(s))

    responses = [
        _mock_response(429, headers={"Retry-After": "4"}),
        _mock_response(503),
        _mock_response(200, json_body={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}),
    ]
    client = MagicMock(spec=httpx.Client)
    client.post.side_effect = responses

    resp = _gemini_post_with_retry(
        client=client,
        url="https://example.test/gen",
        headers={"x-goog-api-key": "SUPER_SECRET_KEY_DO_NOT_LEAK"},
        payload={"contents": []},
        max_retries=3,
    )
    assert resp.status_code == 200
    assert client.post.call_count == 3
    assert sleeps[0] == 4.0  # honored Retry-After
    assert 0.0 < sleeps[1] <= GEMINI_MAX_BACKOFF_SECONDS


def test_gemini_does_not_retry_400_and_never_leaks_api_key(monkeypatch):
    monkeypatch.setattr(llm_provider.time, "sleep", lambda s: pytest.fail("Should not sleep on HTTP 400"))
    secret = "AIzaSyFAKE_SECRET_KEY_1234567890"
    client = MagicMock(spec=httpx.Client)
    client.post.return_value = _mock_response(400, json_body={"error": {"message": "bad schema"}})

    with pytest.raises(LLMProviderError) as exc_info:
        _gemini_post_with_retry(
            client=client,
            url="https://example.test/gen",
            headers={"x-goog-api-key": secret},
            payload={},
        )
    assert client.post.call_count == 1
    assert exc_info.value.reason == "http_400"
    assert secret not in exc_info.value.message


def test_gemini_exhausted_429_and_timeout_raise_structured_errors(monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm_provider.time, "sleep", lambda s: sleeps.append(s))

    client = MagicMock(spec=httpx.Client)
    client.post.return_value = _mock_response(429)
    with pytest.raises(LLMProviderError) as exc_429:
        _gemini_post_with_retry(client=client, url="https://example.test/gen", headers={}, payload={})
    assert client.post.call_count == GEMINI_MAX_RETRIES + 1
    assert len(sleeps) == GEMINI_MAX_RETRIES
    assert exc_429.value.reason == "http_429"
    assert exc_429.value.status_code == 429

    client_to = MagicMock(spec=httpx.Client)
    client_to.post.side_effect = httpx.ReadTimeout("timed out")
    with pytest.raises(LLMProviderError) as exc_to:
        _gemini_post_with_retry(client=client_to, url="https://example.test/gen", headers={}, payload={})
    assert exc_to.value.reason == "timeout"
    assert client_to.post.call_count == 1


def test_mutating_tool_never_retried_or_duplicated_on_mid_turn_gemini_failure(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key-not-real")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    tool_calls = []

    def fake_execute(name, args):
        tool_calls.append((name, args))
        return {"ok": True, "item_count": 1}

    def fake_gemini_loop(system_prompt, messages, tools, execute_tool, max_rounds=6):
        # Round 1 executes a mutating action successfully
        execute_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
        # Round 2 fails with exhausted 429
        raise LLMProviderError(provider="gemini", reason="http_429", status_code=429, message="HTTP 429")

    monkeypatch.setattr(llm_provider, "_run_gemini_loop", fake_gemini_loop)
    try:
        res = call_configured_llm("sys", [{"role": "user", "content": "add D0001"}], [], fake_execute)
        assert res is not None
        assert res.error is True
        assert res.provider == "gemini_error"
        assert res.fallback_used is False
        assert res.fallback_reason == "http_429"
        assert len(tool_calls) == 1  # add_to_cart executed EXACTLY once
    finally:
        get_settings.cache_clear()


def test_genie_fallback_sets_attribution_and_eval_rejects_silent_fallback(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key-not-real")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    def failing_gemini(*args, **kwargs):
        raise LLMProviderError(provider="gemini", reason="http_429", status_code=429, message="Rate limited")

    monkeypatch.setattr(llm_provider, "_run_gemini_loop", failing_gemini)
    try:
        h, _ = make_eval_headers(diet="veg", city="Delhi")
        chat = client.post("/api/agent/chat", headers=h, json={"message": "something nice"})
        assert chat.status_code == 200
        body = chat.json()
        assert body["provider"] == "local_rule_engine"
        assert body["requested_provider"] == "gemini"
        assert body["fallback_used"] is True
        assert body["fallback_reason"] == "http_429"

        # Eval harness must NOT count fallback as a live Gemini PASS
        from scripts.run_eval import evaluate_intent

        eval_res = evaluate_intent(
            client,
            {
                "id": 999,
                "profile": {"diet": "veg", "allergens": [], "city": "Delhi"},
                "text": "something nice",
                "expect": {"asks_clarifying_question": True},
            },
            expected_provider="gemini",
        )
        assert eval_res["passed"] is False
        assert eval_res["provider_mismatch"] is True
        assert eval_res["requested_provider"] == "gemini"
        assert eval_res["actual_provider"] == "local_rule_engine"
        assert eval_res["fallback_used"] is True
        assert eval_res["fallback_reason"] == "http_429"
    finally:
        get_settings.cache_clear()


def test_other_providers_preserved(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    get_settings.cache_clear()
    assert get_settings().active_llm_provider() == "openai"

    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-anth")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    get_settings.cache_clear()
    assert get_settings().active_llm_provider() == "anthropic"

    monkeypatch.setenv("LLM_PROVIDER", "local")
    get_settings.cache_clear()
    assert get_settings().active_llm_provider() == "local"
    get_settings.cache_clear()


def test_env_vars_strip_whitespace_and_crlf(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "  fake-key-with-crlf\r\n")
    monkeypatch.setenv("LLM_MODEL", "  gemini-2.5-flash\r\n")
    monkeypatch.setenv("LLM_PROVIDER", " gemini \n")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", " gemini-flash-lite-latest , gemini-3.5-flash-lite , gemini-flash-lite-latest ")
    get_settings.cache_clear()
    try:
        s = get_settings()
        assert s.gemini_api_key == "fake-key-with-crlf"
        assert s.llm_model == "gemini-2.5-flash"
        assert s.llm_provider == "gemini"
        assert s.llm_fallback_model_list == ["gemini-flash-lite-latest", "gemini-3.5-flash-lite"]
    finally:
        get_settings.cache_clear()


def test_gemini_model_failover_primary_503_to_secondary_200_no_duplicate_mutation(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-failover-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-primary-test")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "gemini-flash-lite-latest,gemini-3.5-flash-lite")
    monkeypatch.setattr(llm_provider.time, "sleep", lambda _s: None)
    get_settings.cache_clear()

    seen_urls = []
    seen_payloads = []
    mutating_calls = []

    def fake_post(self, url, **kwargs):
        seen_urls.append(url)
        seen_payloads.append(kwargs.get("json") or {})
        if "gemini-primary-test" in url:
            return _mock_response(503, json_body={"error": {"status": "UNAVAILABLE", "message": "Overloaded"}})
        return _mock_response(
            200,
            json_body={
                "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 12},
                "candidates": [{"content": {"parts": [{"text": "Recovered on secondary model!"}]}}],
            },
        )

    def fake_exec(name, args):
        if name in llm_provider.MUTATING_TOOLS:
            mutating_calls.append(name)
        return {"ok": True}

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    try:
        res = llm_provider._run_gemini_loop("sys", [{"role": "user", "content": "hi"}], [], fake_exec)
        assert res.model == "gemini-flash-lite-latest"
        assert res.content == "Recovered on secondary model!"
        assert len(mutating_calls) == 0
        # Confirm generationConfig sent (thinkingConfig omitted for non-2.5 flash-lite models)
        gen_cfg = seen_payloads[-1].get("generationConfig", {})
        assert gen_cfg.get("temperature") == 0.2
        assert gen_cfg.get("maxOutputTokens") == 1024
        assert "thinkingConfig" not in gen_cfg
        assert any("gemini-primary-test" in u for u in seen_urls)
        assert any("gemini-flash-lite-latest" in u for u in seen_urls)
    finally:
        get_settings.cache_clear()


def test_gemini_no_failover_after_mutating_tool_executed(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-failover-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-primary-test")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "gemini-2.5-flash")
    monkeypatch.setattr(llm_provider.time, "sleep", lambda _s: None)
    get_settings.cache_clear()

    mutating_calls = []
    calls = [0]

    def fake_post(self, url, **kwargs):
        calls[0] += 1
        if "gemini-2.5-flash" in url:
            pytest.fail("Must NOT fail over to secondary model after mutating tool succeeded!")
        if calls[0] == 1:
            return _mock_response(
                200,
                json_body={
                    "candidates": [{"content": {"parts": [{"functionCall": {"name": "add_to_cart", "args": {"dish_id": "D0001"}}}]}}]
                },
            )
        return _mock_response(503, json_body={"error": {"status": "UNAVAILABLE", "message": "Overloaded"}})

    def fake_exec(name, args):
        if name in llm_provider.MUTATING_TOOLS:
            mutating_calls.append(name)
        return {"ok": True, "item_count": 1}

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    try:
        with pytest.raises(LLMProviderError) as exc_info:
            llm_provider._run_gemini_loop("sys", [{"role": "user", "content": "add"}], [], fake_exec)
        assert exc_info.value.status_code == 503
        assert len(mutating_calls) == 1
    finally:
        get_settings.cache_clear()


def test_gemini_safe_4xx_error_extraction_scrubs_api_key(monkeypatch):
    monkeypatch.setattr(llm_provider.time, "sleep", lambda _s: pytest.fail("4xx must not retry"))
    emitted = []
    monkeypatch.setattr(llm_provider, "emit_event", lambda name, payload, severity="info", **kw: emitted.append((name, payload)))

    secret_key = "AIzaSyFAKE_SUPER_SECRET_KEY_987654"
    aq_key = "AQ.Ab8RN6FAKE_TEST_TOKEN.12345"
    long_msg = f"API key not valid: {secret_key} and {aq_key}. " + ("details " * 40)
    client = MagicMock(spec=httpx.Client)
    client.post.return_value = _mock_response(
        403,
        json_body={"error": {"code": 403, "status": "PERMISSION_DENIED", "message": long_msg}},
    )

    with pytest.raises(LLMProviderError) as exc_info:
        _gemini_post_with_retry(
            client=client,
            url="https://example.test/gen",
            headers={"x-goog-api-key": secret_key},
            payload={},
            model_name="gemini-flash-lite-latest",
        )
    assert client.post.call_count == 1
    err_text = exc_info.value.message
    assert "PERMISSION_DENIED" in err_text
    assert secret_key not in err_text
    assert aq_key not in err_text
    assert "[REDACTED]" in err_text

    http_events = [p for n, p in emitted if n == "llm_http_response"]
    assert len(http_events) == 1
    assert http_events[0]["error_status"] == "PERMISSION_DENIED"
    assert secret_key not in http_events[0]["error_message"]
    assert aq_key not in http_events[0]["error_message"]
    assert len(http_events[0]["error_message"]) <= 240


def test_gemini_max_rounds_runs_tool_free_final_synthesis(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-synth-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-flash-lite-latest")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "")
    get_settings.cache_clear()

    seen_payloads = []

    def fake_post(self, url, **kwargs):
        payload = kwargs.get("json") or {}
        seen_payloads.append(payload)
        if "tools" in payload:
            # Always emit a tool call until max_rounds is exhausted
            idx = len(seen_payloads)
            return _mock_response(
                200,
                json_body={
                    "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20},
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "search_restaurants" if idx == 1 else "get_menu",
                                            "args": {"city": "Bengaluru"} if idx == 1 else {"restaurant_id": "R001"},
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                },
            )
        # Final tool-free synthesis call
        return _mock_response(
            200,
            json_body={
                "usageMetadata": {"promptTokenCount": 180, "candidatesTokenCount": 40},
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Here are 2 great veg options under ₹300 from Spice Garden: Paneer Biryani (₹220) and Veg Pulao (₹180)."}
                            ]
                        }
                    }
                ],
            },
        )

    def fake_exec(name, args):
        if name == "search_restaurants":
            return {"ok": True, "count": 1, "restaurants": [{"id": "R001", "name": "Spice Garden"}]}
        return {"ok": True, "restaurant": {"id": "R001", "name": "Spice Garden"}, "eligible_count": 2, "dishes": []}

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    try:
        res = llm_provider._run_gemini_loop(
            "You are Genie.",
            [{"role": "user", "content": "Find veg biryani"}],
            [],
            fake_exec,
            max_rounds=2,
        )
        assert len(seen_payloads) == 3  # 2 tool rounds + 1 tool-free synthesis round
        assert "tools" in seen_payloads[0]
        assert "tools" in seen_payloads[1]
        assert "tools" not in seen_payloads[2]
        assert "generationConfig" in seen_payloads[2]
        assert "Spice Garden" in res.content
        assert "I checked the menus" not in res.content
        assert res.rounds_completed == 3
        assert res.input_tokens == 380
        assert res.output_tokens == 80
    finally:
        get_settings.cache_clear()
