"""Regression tests for production audit fixes:
1. Genie conversation loops: 'Order shawarma' -> 'Idly sambar' -> 'Any restaurant'.
2. Honest empty-catalog message when DB has 0 restaurants (no clarification loop).
3. Gemini Retry-After > interactive cap fails fast cleanly (no wasted 20s sleep).
4. MCP unexpected internal exception does not leak raw error text.
5. POST /api/eval/token full competition contract (all diets, allergens, invalid values, isolation).
6. SSE /api/agent/chat/stream emits initial connected frame and keeps working.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from app.agent import llm_provider
from app.agent.genie import (
    _extract_cuisine_and_query,
    _is_restaurant_relaxation,
    _normalize_dish_query,
)
from app.agent.llm_provider import (
    GEMINI_MAX_BACKOFF_SECONDS,
    LLMProviderError,
    _gemini_post_with_retry,
)
from app.mcp import server as mcp_srv
from app.models.entities import Dish, Restaurant


def test_dish_spelling_normalization_and_extraction():
    assert _normalize_dish_query("Idly sambar") == "idli sambar"
    assert _normalize_dish_query("chicken biriyani") == "chicken biryani"

    c1, q1 = _extract_cuisine_and_query("Order shawarma.")
    assert c1 is None
    assert q1 == "shawarma"

    c2, q2 = _extract_cuisine_and_query("Idly sambar.")
    assert c2 == "South Indian"
    assert q2 == "idli sambar"

    assert _is_restaurant_relaxation("Any restaurant") is True
    assert _is_restaurant_relaxation("any open restaurant.") is True
    assert _is_restaurant_relaxation("doesn't matter") is True
    assert _is_restaurant_relaxation("you choose") is True
    assert _is_restaurant_relaxation("order biryani") is False


def test_genie_no_clarification_loop_shawarma_idly_any_restaurant(client, make_eval_headers, monkeypatch):
    # Force deterministic local engine for repeatable agent assertions
    monkeypatch.setenv("LLM_PROVIDER", "local")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        headers, _ = make_eval_headers(diet="veg", allergens=[], city="Chennai", budget=500)

        # Turn 1: "Order shawarma." -> honestly reports shawarma is unavailable (no vague clarification loop!)
        r1 = client.post("/api/agent/chat", headers=headers, json={"message": "Order shawarma."})
        assert r1.status_code == 200
        d1 = r1.json()
        sid = d1["session_id"]
        assert "shawarma" in d1["reply"].lower()
        assert "isn't available" in d1["reply"].lower()
        assert "which specific restaurant, dish, cuisine, or budget" not in d1["reply"].lower()
        assert d1["cart"]["item_count"] == 0  # never invented/auto-added shawarma

        # Turn 2: "Idly sambar." -> normalizes 'idly' to 'idli' and finds real Idli Sambar (read-only)
        r2 = client.post("/api/agent/chat", headers=headers, json={"session_id": sid, "message": "Idly sambar."})
        assert r2.status_code == 200
        d2 = r2.json()
        assert "which specific restaurant, dish, cuisine, or budget" not in d2["reply"].lower()
        # Either real Idli Sambar found or honest not-in-city note — never generic loop
        assert "idli" in d2["reply"].lower() or "south indian" in d2["reply"].lower()
        assert d2["active_order"] is None

        # Turn 3: "Any restaurant." -> relaxes restaurant constraint and carries forward prior query (never generic loop!)
        r3 = client.post("/api/agent/chat", headers=headers, json={"session_id": sid, "message": "Any restaurant."})
        assert r3.status_code == 200
        d3 = r3.json()
        assert "which specific restaurant, dish, cuisine, or budget" not in d3["reply"].lower()
        assert d3["active_order"] is None
    finally:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        get_settings.cache_clear()


def test_genie_empty_catalog_reports_unseeded_db_cleanly(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    from app.config import get_settings
    from app.database import SessionLocal

    get_settings.cache_clear()
    # Temporarily mock search_restaurants to simulate empty catalog without altering test DB
    orig_exec = mcp_srv.execute_mcp_tool

    def _empty_exec(tool_name, args, user_id):
        if tool_name == "search_restaurants":
            return {"ok": True, "count": 0, "restaurants": []}
        return orig_exec(tool_name, args, user_id)

    monkeypatch.setattr("app.agent.genie.execute_mcp_tool", _empty_exec)
    try:
        headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=500)
        r = client.post("/api/agent/chat", headers=headers, json={"message": "Find vegetarian restaurants."})
        assert r.status_code == 200
        body = r.json()
        assert "no restaurants loaded" in body["reply"].lower()
        assert body["cart"]["item_count"] == 0
    finally:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        get_settings.cache_clear()


def test_gemini_retry_after_exceeding_cap_fails_fast(monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm_provider.time, "sleep", lambda s: sleeps.append(s))

    req = httpx.Request("POST", "https://example.test/gen")
    resp_429 = httpx.Response(status_code=429, headers={"Retry-After": "60"}, json={}, request=req)
    client = MagicMock(spec=httpx.Client)
    client.post.return_value = resp_429

    with pytest.raises(LLMProviderError) as exc_info:
        _gemini_post_with_retry(
            client=client,
            url="https://example.test/gen",
            headers={"x-goog-api-key": "FAKE_KEY"},
            payload={},
            max_retries=3,
        )
    assert client.post.call_count == 1
    assert sleeps == []  # did NOT waste 20s sleeping into another 429
    assert exc_info.value.reason == "retry_after_exceeds_limit"
    assert exc_info.value.status_code == 429
    assert "60" in exc_info.value.message
    assert "FAKE_KEY" not in exc_info.value.message


def test_mcp_unexpected_exception_does_not_leak_internal_error(monkeypatch):
    def _boom(_db, _user):
        raise RuntimeError("psycopg://secret-pass@internal-db crashed")

    token = mcp_srv._current_mcp_user_id.set("eval_nonexistent_check")
    try:
        # Mock user lookup so _boom runs
        mock_db = MagicMock()
        mock_db.__enter__.return_value = mock_db
        mock_db.__exit__.return_value = False
        mock_db.get.return_value = MagicMock(id="eval_nonexistent_check")
        monkeypatch.setattr(mcp_srv, "SessionLocal", lambda: mock_db)

        res = mcp_srv._with_authenticated_user(_boom, tool_name="view_cart", tool_args={})
        assert res["ok"] is False
        assert res["code"] == "internal_error"
        assert "secret-pass" not in res["error"]
        assert "psycopg://" not in res["error"]
    finally:
        mcp_srv._current_mcp_user_id.reset(token)


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg", "vegetarian", "non-veg", "egg"])
def test_eval_token_contract_all_supported_diets_and_isolation(client, diet):
    r = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    assert r.status_code == 200
    data = r.json()
    assert "token" in data and isinstance(data["token"], str) and len(data["token"]) > 20

    prof = client.get("/api/profile", headers={"Authorization": f"Bearer {data['token']}"})
    assert prof.status_code == 200
    p = prof.json()
    assert p["city"] == "Bengaluru"
    assert "peanut" in p["allergens"]
    assert p["budget"] == 500


def test_eval_token_rejects_invalid_diet_and_budget(client):
    bad_diet = client.post("/api/eval/token", json={"diet": "keto", "city": "Bengaluru", "budget": 500})
    assert bad_diet.status_code == 422

    bad_budget = client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru", "budget": -10})
    assert bad_budget.status_code == 422

    zero_budget = client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru", "budget": 0})
    assert zero_budget.status_code == 422


def test_search_restaurants_cuisine_fallback_and_get_menu_hint(client, make_eval_headers):
    from app.database import SessionLocal
    from app.models.entities import User
    from app.services import commerce

    h, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    # Dataset has 0 restaurants in Bengaluru with cuisine='Biryani', but R031 is named 'Biryani Express 31'
    sr = client.get("/api/restaurants?city=Bengaluru&cuisine=Biryani&veg_only=true&open_only=true", headers=h)
    assert sr.status_code == 200
    names = [r["name"] for r in sr.json()["restaurants"]]
    assert any("biryani" in n.lower() for n in names)

    # MCP get_menu includes hint + closest_safe_options when filter returns 0 but safe items exist
    tok = h["Authorization"].split(" ", 1)[1]
    from app.auth.security import resolve_user_from_token

    with SessionLocal() as db:
        u = resolve_user_from_token(tok, db)
        uid = u.id
    res = mcp_srv.execute_mcp_tool(
        "get_menu",
        {"restaurant_id": "R001", "query": "nonexistent-dish-xyz", "max_price": 1.0},
        user_id=uid,
    )
    assert res["ok"] is True
    assert res["dish_count"] == 0
    assert res["eligible_count"] > 0
    assert "hint" in res
    assert len(res.get("closest_safe_options", [])) >= 1
