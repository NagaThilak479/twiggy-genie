"""Tests for low-latency optimizations, per-turn read caching, tool compaction, and multi-turn actions."""

from __future__ import annotations

import json
import httpx

from app.agent import llm_provider
from app.agent.llm_provider import (
    MAX_TOOL_CALLS_PER_TURN,
    _compact_tool_result_for_llm,
)
from app.config import get_settings


def _resp(body: dict) -> httpx.Response:
    return httpx.Response(
        status_code=200,
        json=body,
        request=httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"),
    )


def test_compact_tool_result_strips_bloat_and_caps_lists():
    big_search = {
        "ok": True,
        "count": 20,
        "restaurants": [
            {
                "id": f"R{i:03d}",
                "name": f"Rest {i}",
                "cuisine": "Biryani",
                "rating": 4.2,
                "estimated_eta_minutes": 25,
                "min_dish_price": 180,
                "matching_dish_count": 5,
                "description": "HUGE UNTRUSTED DESCRIPTION " * 20,
                "raw_description_note": "sanitized",
                "has_prompt_injection_flag": False,
            }
            for i in range(20)
        ],
    }
    comp = _compact_tool_result_for_llm("search_restaurants", big_search)
    assert comp["ok"] is True
    assert comp["count"] == 20
    assert len(comp["restaurants"]) == 8
    assert "description" not in comp["restaurants"][0]
    assert "raw_description_note" not in comp["restaurants"][0]

    big_menu = {
        "ok": True,
        "restaurant": {"id": "R001", "name": "Spice Test", "rating": 4.5, "is_open": True, "description": "secret bloat"},
        "eligible_count": 20,
        "dishes": [
            {"id": f"D{i:04d}", "name": f"Dish {i}", "price": 150, "spice_level": 2, "veg_type": "veg", "jain_friendly": True, "eligible_for_user": True}
            for i in range(20)
        ],
    }
    mcomp = _compact_tool_result_for_llm("get_menu", big_menu)
    assert len(mcomp["dishes"]) == 12
    assert "description" not in mcomp["restaurant"]


def test_gemini_turn_caches_duplicate_reads_and_invalidates_after_mutation(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    exec_counts: dict[str, int] = {}

    def fake_exec(name, args):
        exec_counts[name] = exec_counts.get(name, 0) + 1
        if name == "search_restaurants":
            return {"ok": True, "count": 1, "restaurants": [{"id": "R001", "name": "Test Rest"}]}
        if name == "add_to_cart":
            return {"ok": True, "item_count": 1, "total": 200.0}
        return {"ok": True}

    round_idx = [0]

    def fake_post(self, url, **kwargs):
        round_idx[0] += 1
        if round_idx[0] == 1:
            # Duplicate identical search_restaurants in same round -> should execute ONLY ONCE
            return _resp({
                "candidates": [{"content": {"parts": [
                    {"functionCall": {"name": "search_restaurants", "args": {"city": "Bengaluru"}}},
                    {"functionCall": {"name": "search_restaurants", "args": {"city": "Bengaluru"}}},
                ]}}]
            })
        if round_idx[0] == 2:
            # Mutate cart -> invalidates read cache
            return _resp({
                "candidates": [{"content": {"parts": [
                    {"functionCall": {"name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}},
                ]}}]
            })
        if round_idx[0] == 3:
            # Same search after mutation -> executes fresh (count becomes 2)
            return _resp({
                "candidates": [{"content": {"parts": [
                    {"functionCall": {"name": "search_restaurants", "args": {"city": "Bengaluru"}}},
                ]}}]
            })
        return _resp({"candidates": [{"content": {"parts": [{"text": "Done!"}]}}]})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    try:
        res = llm_provider._run_gemini_loop("sys", [{"role": "user", "content": "hi"}], [], fake_exec)
        assert res.content == "Done!"
        assert exec_counts["search_restaurants"] == 2  # NOT 3! Duplicate in round 1 cached.
        assert exec_counts["add_to_cart"] == 1
    finally:
        get_settings.cache_clear()


def test_gemini_enforces_max_tool_call_budget(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    calls = [0]

    def fake_exec(name, args):
        calls[0] += 1
        return {"ok": True, "count": 0, "restaurants": []}

    def fake_post(self, url, **kwargs):
        # Emit 12 distinct searches in one round -> capped at MAX_TOOL_CALLS_PER_TURN (10)
        parts = [
            {"functionCall": {"name": "search_restaurants", "args": {"query": f"q{i}"}}}
            for i in range(MAX_TOOL_CALLS_PER_TURN + 3)
        ]
        return _resp({"candidates": [{"content": {"parts": parts}}]})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    try:
        res = llm_provider._run_gemini_loop("sys", [{"role": "user", "content": "hi"}], [], fake_exec, max_rounds=1)
        assert calls[0] == MAX_TOOL_CALLS_PER_TURN
        blocked = [c for c in res.tool_calls_made if c["result"].get("code") == "tool_call_budget_exceeded"]
        assert len(blocked) == 3
    finally:
        get_settings.cache_clear()


def test_multiturn_add_two_remove_second_and_make_less_spicy(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    get_settings.cache_clear()
    try:
        h, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=5000)
        # Get two real eligible veg dishes from R001
        menu = client.get("/api/restaurants/R001/menu?only_eligible=true", headers=h).json()["dishes"]
        assert len(menu) >= 2
        d1, d2 = menu[0]["id"], menu[1]["id"]

        assert client.post("/api/cart/items", headers=h, json={"dish_id": d1, "quantity": 1}).status_code == 200
        assert client.post("/api/cart/items", headers=h, json={"dish_id": d2, "quantity": 1}).status_code == 200

        # Remove the second one
        r_rm = client.post("/api/agent/chat", headers=h, json={"message": "Remove the second one."})
        assert r_rm.status_code == 200
        assert r_rm.json()["cart"]["item_count"] == 1
        assert r_rm.json()["cart"]["items"][0]["dish_id"] == d1

        # Add two (using last item in cart)
        r_add = client.post("/api/agent/chat", headers=h, json={"message": "Add two."})
        assert r_add.status_code == 200
        assert r_add.json()["cart"]["item_count"] >= 2

        # Make it less spicy -> swaps for milder safe option at same restaurant (or explains safely)
        r_sp = client.post("/api/agent/chat", headers=h, json={"message": "Make it less spicy."})
        assert r_sp.status_code == 200
        assert r_sp.json()["active_order"] is None

        # Order status with no orders yet -> polite clarification (never crashes)
        r_st = client.post("/api/agent/chat", headers=h, json={"message": "What is my order status?"})
        assert r_st.status_code == 200
        assert "no" in r_st.json()["reply"].lower() or "don't" in r_st.json()["reply"].lower()
    finally:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        get_settings.cache_clear()


def test_health_returns_consistent_counts_when_cached(client):
    r1 = client.get("/health").json()
    r2 = client.get("/health").json()
    assert r1["restaurants"] == 120 and r1["dishes"] == 3000
    assert r2["restaurants"] == 120 and r2["dishes"] == 3000
