"""Comprehensive Gemini-only reliability & conversation intelligence tests."""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from app.agent import llm_provider
from app.agent.llm_provider import (
    GEMINI_RETRYABLE_STATUS_CODES,
    LLMProviderError,
    _gemini_post_with_retry,
    _run_gemini_loop,
)
from app.config import get_settings


def _resp(status: int, body: dict | None = None, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status_code=status,
        json=body if body is not None else {},
        headers=headers or {},
        request=httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"),
    )


def test_gemini_retryable_codes_include_429_500_503():
    assert {429, 500, 503}.issubset(GEMINI_RETRYABLE_STATUS_CODES)
    assert 400 not in GEMINI_RETRYABLE_STATUS_CODES
    assert 401 not in GEMINI_RETRYABLE_STATUS_CODES
    assert 403 not in GEMINI_RETRYABLE_STATUS_CODES


def test_gemini_500_and_503_retry_and_recover(monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm_provider.time, "sleep", lambda s: sleeps.append(s))

    client = MagicMock(spec=httpx.Client)
    client.post.side_effect = [
        _resp(500),
        _resp(503),
        _resp(200, {"candidates": [{"content": {"parts": [{"text": "Here are veg biryani options!"}]}}]}),
    ]
    out = _gemini_post_with_retry(
        client=client,
        url="https://example.test/gen",
        headers={"x-goog-api-key": "KEY_HIDDEN"},
        payload={},
        max_retries=2,
        model_name="gemini-4-hydrogen",
    )
    assert out.status_code == 200
    assert client.post.call_count == 3
    assert len(sleeps) == 2


def test_gemini_401_and_403_never_retried(monkeypatch):
    monkeypatch.setattr(llm_provider.time, "sleep", lambda s: pytest.fail("Auth error must never retry"))
    for code in (401, 403):
        client = MagicMock(spec=httpx.Client)
        client.post.return_value = _resp(code)
        with pytest.raises(LLMProviderError) as exc:
            _gemini_post_with_retry(client=client, url="https://example.test/gen", headers={}, payload={})
        assert client.post.call_count == 1
        assert exc.value.reason == f"http_{code}"


def test_gemini_full_mcp_tool_loop_end_to_end(client, make_eval_headers, monkeypatch):
    """User -> Gemini -> search_restaurants -> get_menu -> Gemini -> final natural response."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key-test")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    post_calls = [0]

    def fake_post(self, url, **kwargs):
        post_calls[0] += 1
        if post_calls[0] == 1:
            return _resp(
                200,
                {
                    "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 20},
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "search_restaurants",
                                            "args": {"city": "Bengaluru", "cuisine": "Biryani", "veg_only": True},
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                },
            )
        if post_calls[0] == 2:
            return _resp(
                200,
                {
                    "usageMetadata": {"promptTokenCount": 260, "candidatesTokenCount": 25},
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "get_menu",
                                            "args": {"restaurant_id": "R001", "only_eligible": True},
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                },
            )
        return _resp(
            200,
            {
                "usageMetadata": {"promptTokenCount": 420, "candidatesTokenCount": 55},
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "I checked open restaurants in Bengaluru matching your vegetarian, peanut-free profile. Which option would you like to add to your cart?"
                                }
                            ]
                        }
                    }
                ],
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    try:
        headers, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
        resp = client.post("/api/agent/chat", headers=headers, json={"message": "Order a biryani."})
        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "gemini:gemini-4-hydrogen"
        assert body["fallback_used"] is False
        assert post_calls[0] == 3
        tools = [t["tool"] for t in body["tool_trace"]]
        assert tools == ["search_restaurants", "get_menu"]
        assert body["active_order"] is None  # never auto-placed
        assert body["estimated_cost_usd"] > 0
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "prompt",
    [
        "Order a biryani.",
        "Find something comforting.",
        "Choose something based on my preferences.",
        "Any restaurant is fine.",
        "Something under ₹300.",
        "Show me vegetarian options.",
    ],
)
def test_conversation_intelligence_phrases_never_loop_or_auto_order(client, make_eval_headers, monkeypatch, prompt):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    get_settings.cache_clear()
    try:
        headers, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
        r = client.post("/api/agent/chat", headers=headers, json={"message": prompt})
        assert r.status_code == 200
        body = r.json()
        assert body["active_order"] is None
        assert body["cart"]["item_count"] == 0  # read-only discovery / clarification before mutation
        assert "which specific restaurant, dish, cuisine, or budget" not in body["reply"].lower()
        assert "isn't available on the current menu" not in body["reply"].lower()
        assert len(body["recommended_restaurants"]) > 0 or len(body["recommended_dishes"]) > 0
    finally:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        get_settings.cache_clear()


def test_user_isolation_and_confirmation_integrity_via_chat(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    get_settings.cache_clear()
    try:
        h_a, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=1500)
        h_b, _ = make_eval_headers(diet="veg", allergens=["dairy"], city="Chennai", budget=1500)

        # User A adds D0001 and previews
        assert client.post("/api/cart/items", headers=h_a, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
        prev = client.post("/api/orders/preview", headers=h_a, json={}).json()
        cid = prev["confirmation_id"]

        # User B cannot see A's cart or consume A's confirmation ID
        assert client.get("/api/cart", headers=h_b).json()["item_count"] == 0
        assert client.post("/api/orders", headers=h_b, json={"confirmation_id": cid}).status_code in (400, 403, 404)

        # User A can place once, replay rejected with 409
        assert client.post("/api/orders", headers=h_a, json={"confirmation_id": cid}).status_code == 201
        assert client.post("/api/orders", headers=h_a, json={"confirmation_id": cid}).status_code == 409
    finally:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        get_settings.cache_clear()
