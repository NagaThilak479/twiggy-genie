"""Regression tests for sliding-window rate limiting, JWT logout revocation, and hardened Gemini guards."""

from __future__ import annotations

import httpx

from app.agent import llm_provider
from app.agent.llm_provider import LLMProviderError
from app.auth.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.auth.security import reset_revocation_cache
from app.config import get_settings


def test_sliding_window_limiter_enforces_and_resets():
    lim = SlidingWindowRateLimiter(window_seconds=60)
    ok1, rem1, ra1 = lim.check("k1", limit=2, now=100.0)
    ok2, rem2, ra2 = lim.check("k1", limit=2, now=110.0)
    ok3, rem3, ra3 = lim.check("k1", limit=2, now=120.0)
    assert (ok1, rem1, ra1) == (True, 1, 0)
    assert (ok2, rem2, ra2) == (True, 0, 0)
    assert ok3 is False and rem3 == 0 and ra3 >= 1

    # Different key is unaffected
    ok_other, _, _ = lim.check("k2", limit=2, now=120.0)
    assert ok_other is True

    # Window slides forward -> allowed again
    ok4, _, _ = lim.check("k1", limit=2, now=161.0)
    assert ok4 is True


def test_auth_rate_limit_http_429_and_spoof_resistance(client, monkeypatch):
    from app.main import app as fastapi_app

    rate_limiter.reset()
    s = get_settings()
    orig_limit = s.rate_limit_auth_per_minute
    s.rate_limit_auth_per_minute = 3
    try:
        # Three requests allowed (even if X-Forwarded-For is spoofed differently each time!)
        for i in range(3):
            r = client.post(
                "/api/eval/token",
                json={"diet": "veg", "city": "Bengaluru"},
                headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
            )
            assert r.status_code == 200
            assert r.headers.get("X-RateLimit-Limit") == "3"

        # Fourth request hits 429 despite spoofed X-Forwarded-For header
        blocked = client.post(
            "/api/eval/token",
            json={"diet": "veg", "city": "Bengaluru"},
            headers={"X-Forwarded-For": "203.0.113.99"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["code"] == "rate_limit_exceeded"
        assert int(blocked.headers["Retry-After"]) >= 1
    finally:
        s.rate_limit_auth_per_minute = orig_limit
        rate_limiter.reset()
        _ = fastapi_app


def test_jwt_logout_immediately_revokes_token_and_isolates_users(client, make_eval_headers):
    reset_revocation_cache()
    h_a, tok_a = make_eval_headers(diet="veg", city="Chennai", budget=500)
    h_b, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)

    # Both tokens work initially
    assert client.get("/api/profile", headers=h_a).status_code == 200
    assert client.get("/api/profile", headers=h_b).status_code == 200

    # Logout User A -> revokes User A's token immediately
    lo = client.post("/api/auth/logout", headers=h_a)
    assert lo.status_code == 200
    assert lo.json()["ok"] is True

    # User A's token is now rejected on REST AND MCP
    assert client.get("/api/profile", headers=h_a).status_code == 401
    assert client.get("/api/cart", headers=h_a).status_code == 401
    mcp_r = client.post(
        "/mcp",
        headers=h_a,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp_r.status_code == 401

    # Clearing in-memory cache still blocks via DB RevokedToken table (survives restarts!)
    reset_revocation_cache()
    assert client.get("/api/profile", headers=h_a).status_code == 401

    # User B remains completely unaffected
    assert client.get("/api/profile", headers=h_b).status_code == 200
    assert tok_a != h_b["Authorization"].split()[-1]


def test_gemini_empty_response_and_duplicate_mutating_call_guards(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-unit-test-key")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    try:
        # 1. Empty candidates -> explicit empty_response error (never silent "")
        monkeypatch.setattr(
            llm_provider,
            "_gemini_post_with_retry",
            lambda **kw: httpx.Response(200, json={"candidates": [], "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 0}}),
        )
        try:
            llm_provider._run_gemini_loop("sys", [{"role": "user", "content": "hi"}], [], lambda n, a: {"ok": True})
            raise AssertionError("Expected LLMProviderError for empty candidates")
        except LLMProviderError as exc:
            assert exc.reason == "empty_response"
            assert exc.input_tokens == 50

        # 2. Duplicate mutating tool call in same round executes ONLY ONCE
        calls: list[tuple[str, dict]] = []
        step = {"n": 0}

        def fake_dup_post(**kw):
            step["n"] += 1
            if step["n"] == 1:
                return httpx.Response(
                    200,
                    json={
                        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 40},
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {"functionCall": {"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}},
                                        {"functionCall": {"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}},
                                        {"functionCall": {"name": "search_restaurants", "args": "not-a-dict"}},
                                    ]
                                }
                            }
                        ],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 20},
                    "candidates": [{"content": {"parts": [{"text": "Added once safely."}]}}],
                },
            )

        monkeypatch.setattr(llm_provider, "_gemini_post_with_retry", fake_dup_post)
        res = llm_provider._run_gemini_loop(
            "sys",
            [{"role": "user", "content": "add D0001"}],
            [],
            lambda n, a: (calls.append((n, a)) or {"ok": True}),
        )
        assert [c[0] for c in calls].count("add_to_cart") == 1
        assert ("search_restaurants", {}) in calls
        assert res.rounds_completed == 2
        assert res.content == "Added once safely."
    finally:
        get_settings.cache_clear()
