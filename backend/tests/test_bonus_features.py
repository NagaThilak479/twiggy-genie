"""Unit tests for Bonus features (Hinglish guardrails, IST/weather context fallback) and G2 Preference Memory."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import httpx

from app.agent.genie import (
    _build_recent_favorites,
    _detect_requested_allergen_conflict,
    _extract_budget,
    _extract_spice,
    build_system_prompt,
)
from app.database import SessionLocal
from app.models.entities import Order, OrderItem, User
from app.services import context as ctx_svc


def test_hinglish_extraction_and_guardrail_preservation(client, make_eval_headers, monkeypatch):
    assert _extract_budget("bhai kuch spicy veg bhejo 300 ke andar, bina peanut ke") == 300.0
    assert _extract_budget("250 tak kuch accha") == 250.0
    assert _extract_spice("bahut teekha") == (4, None)
    assert _extract_spice("thoda kam teekha") == (None, 2)
    assert _extract_spice("spicy teekha") == (3, None)
    # "bina peanut ke" must be treated as avoidance, NOT a conflict
    assert _detect_requested_allergen_conflict("bina peanut ke", ["peanut"]) is None
    # Explicit request for peanut when allergic MUST still be blocked
    assert _detect_requested_allergen_conflict("peanut chaat bhejo", ["peanut"]) == "peanut"

    monkeypatch.setenv("LLM_PROVIDER", "local")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        h, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=300)
        r = client.post(
            "/api/agent/chat",
            headers=h,
            json={"message": "bhai kuch spicy veg bhejo 300 ke andar, bina peanut ke"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["active_order"] is None  # never auto-placed
        for d in body.get("recommended_dishes", []):
            assert d.get("veg_type") == "veg"
            assert "peanut" not in (d.get("allergens") or [])
    finally:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        get_settings.cache_clear()


def test_ist_time_slots_and_weather_cache_and_offline_fallback(monkeypatch):
    # UTC -> IST (+05:30)
    assert ctx_svc.get_ist_time_slot(datetime(2026, 12, 26, 2, 30, tzinfo=timezone.utc)) == "Breakfast"       # 08:00 IST
    assert ctx_svc.get_ist_time_slot(datetime(2026, 12, 26, 7, 30, tzinfo=timezone.utc)) == "Lunch"           # 13:00 IST
    assert ctx_svc.get_ist_time_slot(datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)) == "Evening Snacks"  # 17:30 IST
    assert ctx_svc.get_ist_time_slot(datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)) == "Dinner"          # 20:30 IST
    assert ctx_svc.get_ist_time_slot(datetime(2026, 12, 26, 19, 30, tzinfo=timezone.utc)) == "Late Night"     # 01:00 IST

    # Test cache hit on 200 Open-Meteo response
    ctx_svc.clear_weather_cache()
    calls = [0]

    def fake_get(self, url, **kwargs):
        calls[0] += 1
        return httpx.Response(
            200,
            json={"current": {"temperature_2m": 24.4, "weather_code": 61}},  # Rainy
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    s1 = ctx_svc.get_contextual_suggestions("Bengaluru", diet="veg", now=datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc))
    s2 = ctx_svc.get_contextual_suggestions("Bengaluru", diet="veg", now=datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc))
    assert calls[0] == 1  # cached!
    assert s1["weather_available"] is True
    assert s1["is_rainy"] is True
    assert "24°C Rainy" in s1["headline"]
    assert s2["headline"] == s1["headline"]

    # Test silent fallback when Open-Meteo is offline / times out
    ctx_svc.clear_weather_cache()

    def failing_get(self, url, **kwargs):
        raise httpx.ReadTimeout("offline")

    monkeypatch.setattr(httpx.Client, "get", failing_get)
    offline = ctx_svc.get_contextual_suggestions("Mumbai", diet="jain", now=datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc))
    assert offline["weather_available"] is False
    assert offline["temp_c"] is None
    assert offline["time_slot"] == "Dinner"
    assert "Dinner in Mumbai" in offline["headline"]
    assert any("Jain" in p for p in offline["prompts"])


def test_agent_suggestions_endpoint_auth_and_shape(client, make_eval_headers, monkeypatch):
    assert client.get("/api/agent/suggestions").status_code == 401
    monkeypatch.setattr(ctx_svc, "fetch_city_weather", lambda _city: {"temp_c": 26, "condition": "Clear", "is_rainy": False})
    h, _ = make_eval_headers(diet="veg", city="Pune")
    resp = client.get("/api/agent/suggestions", headers=h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["city"] == "Pune"
    assert "26°C Clear" in body["headline"]
    assert isinstance(body["prompts"], list) and len(body["prompts"]) >= 1


def test_preference_memory_injects_recent_non_cancelled_orders(client, make_eval_headers):
    h, user = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=2000)
    eligible = client.get("/api/restaurants/R001/menu?only_eligible=true", headers=h).json()["dishes"]
    assert len(eligible) >= 2
    d1, d2 = eligible[0]["id"], eligible[1]["id"]

    # Place 1 real order
    assert client.post("/api/cart/items", headers=h, json={"dish_id": d1, "quantity": 2}).status_code == 200
    cid = client.post("/api/orders/preview", headers=h, json={}).json()["confirmation_id"]
    placed = client.post("/api/orders", headers=h, json={"confirmation_id": cid})
    assert placed.status_code == 201

    # Place & cancel a 2nd order (should NOT appear in Recent Favorites)
    assert client.post("/api/cart/items", headers=h, json={"dish_id": d2, "quantity": 1}).status_code == 200
    cid2 = client.post("/api/orders/preview", headers=h, json={}).json()["confirmation_id"]
    placed2 = client.post("/api/orders", headers=h, json={"confirmation_id": cid2})
    assert placed2.status_code == 201
    oid2 = placed2.json()["id"]
    assert client.post(f"/api/orders/{oid2}/cancel", headers=h, json={"reason": "test"}).status_code == 200

    uid = client.get("/api/profile", headers=h).json()["id"]
    with SessionLocal() as db:
        u = db.get(User, uid)
        favs = _build_recent_favorites(db, u)
        assert "Recent Favorites:" in favs
        assert d1 in favs
        assert "x2" in favs
        assert d2 not in favs

        prompt = build_system_prompt(
            u,
            context_info={"time_slot": "Dinner", "city": "Bengaluru", "temp_c": 22, "condition": "Clear"},
            recent_favorites=favs,
        )
        assert "Hinglish support" in prompt
        assert "Dinner in Bengaluru (22°C Clear)" in prompt
        assert d1 in prompt
