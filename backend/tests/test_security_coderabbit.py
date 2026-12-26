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
