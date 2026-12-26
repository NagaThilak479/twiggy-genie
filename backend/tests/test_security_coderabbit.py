"""Regression tests for CodeRabbit security audit findings (#1–#11)."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_tracking_popups_avoid_html_strings_xss():
    """Findings #1 & #2: Delivery, restaurant, and courier popups must use DOM textContent."""
    src = (PROJECT_ROOT / "frontend" / "src" / "components" / "OrderTrackingView.tsx").read_text(encoding="utf-8")
    assert "function makePopupNode(" in src
    assert ".textContent = title" in src
    assert ".textContent = subtitle" in src
    # Never interpolate HTML strings into bindPopup(...) or setPopupContent(...)
    assert not re.search(r"bindPopup\(\s*[`'\"].*<", src), "Found HTML string passed to bindPopup"
    assert not re.search(r"setPopupContent\(\s*[`'\"].*<", src), "Found HTML string passed to setPopupContent"
    assert src.count("makePopupNode(") >= 4  # restaurant, destination, courier bindPopup, courier setPopupContent


def test_eval_runner_releases_lock_on_startup_failure_and_rejects_null_bytes(monkeypatch):
    """Finding #5: _EVAL_LOCK must release on startup error; null bytes rejected in model/group_name."""
    import pytest
    from app.observability import runner

    # Null byte checks
    with pytest.raises(ValueError, match="null"):
        runner.start_evaluation_run(
            owner_user_id="dev1",
            mode="single",
            requested_provider="local",
            requested_model="gemini\x00bad",
            intent_id=1,
        )
    assert not runner._EVAL_LOCK.locked()

    with pytest.raises(ValueError, match="null"):
        runner.start_evaluation_run(
            owner_user_id="dev1",
            mode="group",
            requested_provider="local",
            group_name="quick\x00smoke",
        )
    assert not runner._EVAL_LOCK.locked()

    # Startup failure inside load_dataset_intents must release _EVAL_LOCK
    def _boom():
        raise RuntimeError("dataset missing")

    monkeypatch.setattr(runner, "load_dataset_intents", _boom)
    with pytest.raises(RuntimeError, match="dataset missing"):
        runner.start_evaluation_run(
            owner_user_id="dev1",
            mode="single",
            requested_provider="local",
            intent_id=1,
        )
    assert not runner._EVAL_LOCK.locked()


def test_allergens_are_capped_bounded_and_deduped():
    """Finding #6: normalize_allergens caps count/length and dedupes via set."""
    from app.guardrails.safety import MAX_ALLERGENS, MAX_ALLERGEN_LEN, normalize_allergens

    noisy = ["peanut", "peanuts", "PEANUT", "x" * (MAX_ALLERGEN_LEN + 10)] + [f"alg{i}" for i in range(60)]
    out = normalize_allergens(noisy)
    assert len(out) == MAX_ALLERGENS
    assert out[0] == "peanut"
    assert len(set(out)) == len(out)
    assert all(len(item) <= MAX_ALLERGEN_LEN for item in out)


def test_exclusions_are_capped_bounded_and_precompiled():
    """Finding #7: exclusion terms are capped/length-bounded and patterns compile once."""
    from app.guardrails.safety import (
        MAX_EXCLUSIONS,
        MAX_EXCLUSION_LEN,
        check_dish_exclusions,
        compile_exclusion_patterns,
        normalize_exclusions,
    )

    noisy = ["chicken", "CHICKEN", "y" * (MAX_EXCLUSION_LEN + 5)] + [f"term{i}" for i in range(40)]
    norm = normalize_exclusions(noisy)
    assert len(norm) == MAX_EXCLUSIONS
    assert norm[0] == "chicken"
    assert len(set(norm)) == len(norm)
    assert all(len(t) <= MAX_EXCLUSION_LEN for t in norm)

    compiled = compile_exclusion_patterns(["chicken", "paneer"])
    ok1, reason1 = check_dish_exclusions("Chicken Tikka", None, compiled_patterns=compiled)
    assert not ok1 and "chicken" in (reason1 or "")
    ok2, _ = check_dish_exclusions("Masala Dosa", None, compiled_patterns=compiled)
    assert ok2


def test_demo_tracking_cannot_overwrite_live_gps_courier(client, make_eval_headers, monkeypatch):
    """Finding #8: demo start/step must fail with 409 once a live GPS courier exists."""
    from app.config import get_settings

    monkeypatch.setenv("DELIVERY_PARTNER_API_KEY", "test-partner-key-xyz")
    get_settings.cache_clear()
    try:
        headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)
        rests = client.get("/api/restaurants", params={"city": "Bengaluru", "open_only": True, "limit": 5}, headers=headers).json()["restaurants"]
        dish_id = None
        for r in rests:
            dishes = client.get(f"/api/restaurants/{r['id']}/menu", params={"only_eligible": True}, headers=headers).json()["dishes"]
            if dishes:
                dish_id = dishes[0]["id"]
                break
        assert dish_id
        assert client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=headers).status_code == 200
        prev = client.post("/api/orders/preview", json={"override_budget": True}, headers=headers).json()
        order = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=headers).json()
        order_id = order["id"]

        # Record a real LIVE_GPS update via partner API key
        gps = client.post(
            f"/api/orders/{order_id}/location",
            headers={"X-Delivery-Api-Key": "test-partner-key-xyz"},
            json={
                "delivery_partner_id": "LIVE-PARTNER-9",
                "delivery_partner_name": "Real Courier",
                "latitude": 12.9716,
                "longitude": 77.5946,
            },
        )
        assert gps.status_code == 200, gps.text

        # Demo step and demo start must BOTH be rejected with 409
        step_resp = client.post(f"/api/orders/{order_id}/tracking/demo", headers=headers, json={"action": "step"})
        assert step_resp.status_code == 409
        start_resp = client.post(f"/api/orders/{order_id}/tracking/demo", headers=headers, json={"action": "start"})
        assert start_resp.status_code == 409

        # Live courier identity and source remain untouched
        snap = client.get(f"/api/orders/{order_id}/tracking", headers=headers).json()
        assert snap["partner_id"] == "LIVE-PARTNER-9"
        assert snap["source_mode"] == "LIVE_GPS"
    finally:
        monkeypatch.delenv("DELIVERY_PARTNER_API_KEY", raising=False)
        get_settings.cache_clear()


def test_concurrent_cart_adds_never_mix_restaurants(client, make_eval_headers):
    """Finding #9: concurrent add_to_cart calls must never leave items from two restaurants."""
    import concurrent.futures
    from app.database import SessionLocal
    from app.models.entities import User
    from app.services import commerce

    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=2000)
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    rests = client.get("/api/restaurants", params={"city": "Bengaluru", "open_only": True, "limit": 10}, headers=headers).json()["restaurants"]

    picks = []
    for r in rests:
        dishes = client.get(f"/api/restaurants/{r['id']}/menu", params={"only_eligible": True}, headers=headers).json()["dishes"]
        if dishes:
            picks.append((r["id"], dishes[0]["id"]))
        if len(picks) == 2:
            break
    assert len(picks) == 2

    def _add(dish_id: str):
        with SessionLocal() as db:
            user = db.get(User, user_id)
            try:
                commerce.add_to_cart(db, user, dish_id=dish_id, quantity=1, replace_cart=False)
                return "ok"
            except commerce.CommerceError as exc:
                return exc.code

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(_add, [picks[0][1], picks[1][1]]))

    assert outcomes.count("ok") == 1
    assert outcomes.count("multiple_restaurants") == 1
    cart = client.get("/api/cart", headers=headers).json()
    rest_ids = {item["restaurant_id"] for item in cart["items"]}
    assert len(rest_ids) == 1


def test_cancelled_order_never_becomes_active_again(client, make_eval_headers):
    """Finding #10: cancelled order must stay CANCELLED even if tracking updates arrive."""
    import pytest
    from app.database import SessionLocal
    from app.models.entities import Order
    from app.services import tracking

    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)
    rests = client.get("/api/restaurants", params={"city": "Bengaluru", "open_only": True, "limit": 5}, headers=headers).json()["restaurants"]
    dish_id = None
    for r in rests:
        dishes = client.get(f"/api/restaurants/{r['id']}/menu", params={"only_eligible": True}, headers=headers).json()["dishes"]
        if dishes:
            dish_id = dishes[0]["id"]
            break
    assert dish_id
    assert client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=headers).status_code == 200
    prev = client.post("/api/orders/preview", json={"override_budget": True}, headers=headers).json()
    order = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=headers).json()
    order_id = order["id"]

    # Cancel order in DB
    cancel = client.post(f"/api/orders/{order_id}/cancel", headers=headers, json={"reason": "changed mind"})
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"

    # Simulate stale ORM object whose in-memory status was still PLACED
    with SessionLocal() as db:
        stale_order = db.get(Order, order_id)
        stale_order.status = "PLACED"
        with pytest.raises(ValueError, match="CANCELLED"):
            tracking.record_location_update(
                db=db,
                order=stale_order,
                partner_id="DEMO-COURIER-01",
                lat=12.9716,
                lng=77.5946,
                source=tracking.SOURCE_DEMO_SIMULATION,
                target_order_status="OUT_FOR_DELIVERY",
            )
    with SessionLocal() as db:
        fresh = db.get(Order, order_id)
        assert fresh.status == "CANCELLED"


def test_tracking_stream_closes_after_logout_or_expiry(client, make_eval_headers):
    """Finding #11: tracking SSE token helper rejects expired and revoked (logged-out) tokens."""
    from datetime import datetime, timedelta, timezone
    from app.auth.security import decode_access_token
    from app.routers.tracking import _is_stream_token_valid

    headers, token = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    payload = decode_access_token(token)
    assert _is_stream_token_valid(payload["jti"], payload["exp"]) is True

    past_exp = int((datetime.now(timezone.utc) - timedelta(seconds=5)).timestamp())
    assert _is_stream_token_valid(payload["jti"], past_exp) is False

    # After logout, the token JTI is revoked and the stream validator rejects it
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert _is_stream_token_valid(payload["jti"], payload["exp"]) is False
