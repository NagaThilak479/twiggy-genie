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
