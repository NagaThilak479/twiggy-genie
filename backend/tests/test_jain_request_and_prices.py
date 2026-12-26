"""Regression tests for Jain request hard-filtering (nonveg profile) and exact price grounding."""

from __future__ import annotations

from sqlalchemy import select

from app.agent import genie
from app.agent.genie import _ground_reply_prices, run_genie_turn
from app.agent.llm_provider import LLMResult, _compact_tool_result_for_llm
from app.database import SessionLocal
from app.models.entities import Dish, Restaurant, User
from app.services import commerce


def _find_mixed_bengaluru_restaurant():
    """Find an open Bengaluru restaurant that has BOTH nonveg/non-jain AND jain_friendly veg dishes."""
    with SessionLocal() as db:
        rests = db.scalars(
            select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
        ).all()
        for r in rests:
            dishes = db.scalars(select(Dish).where(Dish.restaurant_id == r.id)).all()
            name_counts = {}
            for d in dishes:
                k = d.name.strip().lower()
                name_counts[k] = name_counts.get(k, 0) + 1
            jain_d = [
                d for d in dishes
                if d.veg_type == "veg" and d.jain_friendly is True and name_counts.get(d.name.strip().lower()) == 1
            ]
            nonveg_d = [d for d in dishes if d.veg_type == "nonveg"]
            if jain_d and nonveg_d:
                return r.id, jain_d[0], nonveg_d[0]
    raise AssertionError("Expected an open Bengaluru restaurant with both Jain and nonveg dishes")


def test_commerce_get_menu_jain_only_blocks_nonveg_for_nonveg_user(client, make_eval_headers):
    rest_id, jain_dish, nonveg_dish = _find_mixed_bengaluru_restaurant()
    headers, _ = make_eval_headers(diet="nonveg", city="Bengaluru", budget=1000)
    uid = client.get("/api/auth/me", headers=headers).json()["id"]

    with SessionLocal() as db:
        user = db.get(User, uid)
        menu = commerce.get_menu(db, user, rest_id, only_eligible=True, jain_only=True)
        assert menu.dish_count > 0
        for d in menu.dishes:
            assert d.veg_type == "veg", f"Leaked non-veg dish {d.name} ({d.veg_type})"
            assert d.jain_friendly is True, f"Leaked non-Jain dish {d.name}"
        dish_ids = {d.id for d in menu.dishes}
        assert jain_dish.id in dish_ids
        assert nonveg_dish.id not in dish_ids


def test_llm_path_jain_request_hard_filters_cards_blocks_cart_and_fixes_price(client, make_eval_headers, monkeypatch):
    """Simulate Gemini ignoring jain_only, trying to add nonveg dish, and quoting wrong price."""
    rest_id, jain_dish, nonveg_dish = _find_mixed_bengaluru_restaurant()
    headers, _ = make_eval_headers(diet="nonveg", city="Bengaluru", budget=1000)
    uid = client.get("/api/auth/me", headers=headers).json()["id"]

    wrong_price = int(jain_dish.price) + 123
    blocked_result_holder = {}

    def _fake_llm(system_prompt, messages, tools, execute_tool):
        # Model omits jain_only on get_menu on purpose — backend wrapper must enforce it!
        menu_res = execute_tool("get_menu", {"restaurant_id": rest_id})
        assert menu_res["ok"] is True
        # Model attempts to add non-veg dish (e.g., Rogan Josh) during a Jain request
        blocked_result_holder["res"] = execute_tool("add_to_cart", {"dish_id": nonveg_dish.id, "quantity": 1})
        return LLMResult(
            content=(
                f"Here is a light Jain option:\n"
                f"- {jain_dish.name} — ₹{wrong_price}\n"
                f"Budget target: under ₹500"
            ),
            provider="gemini",
            model="gemini-flash-lite-latest",
        )

    monkeypatch.setattr(genie, "call_configured_llm", _fake_llm)

    with SessionLocal() as db:
        user = db.get(User, uid)
        resp = run_genie_turn(db=db, user=user, message="Get me a light Jain lunch")

    # 1. Nonveg dish was blocked from cart
    assert blocked_result_holder["res"]["ok"] is False
    assert blocked_result_holder["res"]["code"] == "diet_violation"
    assert resp.cart["item_count"] == 0

    # 2. Recommended dish cards contain ONLY Jain-friendly veg dishes
    assert len(resp.recommended_dishes) > 0
    for d in resp.recommended_dishes:
        assert d["veg_type"] == "veg", f"Card leaked nonveg dish {d['name']}"
        assert d["jain_friendly"] is True, f"Card leaked non-Jain dish {d['name']}"

    # 3. Wrong quoted price was corrected to exact tool-result price; budget line preserved
    expected_price = f"₹{int(jain_dish.price)}" if abs(jain_dish.price - round(jain_dish.price)) < 1e-6 else f"₹{jain_dish.price:.2f}"
    assert f"₹{wrong_price}" not in resp.reply
    assert f"{jain_dish.name} — {expected_price}" in resp.reply
    assert "under ₹500" in resp.reply


def test_local_agent_jain_lunch_for_nonveg_user_only_returns_jain(client, make_eval_headers, monkeypatch):
    headers, _ = make_eval_headers(diet="nonveg", city="Bengaluru", budget=500)
    uid = client.get("/api/auth/me", headers=headers).json()["id"]

    def _force_local(*args, **kwargs):
        from app.agent.llm_provider import LLMProviderError
        raise LLMProviderError("gemini", "forced_local", "test")

    monkeypatch.setattr(genie, "call_configured_llm", _force_local)

    with SessionLocal() as db:
        user = db.get(User, uid)
        resp = run_genie_turn(db=db, user=user, message="Get me a light Jain lunch")

    for d in resp.recommended_dishes:
        assert d["veg_type"] == "veg"
        assert d["jain_friendly"] is True


def test_ground_reply_prices_handles_variants_and_preserves_totals():
    dishes = [
        {"name": "Masala Dosa", "price": 180.0},
        {"name": "Masala Dosa (Large)", "price": 341.0},
    ]
    raw = (
        "- Masala Dosa (Large) — ₹180\n"
        "- Masala Dosa — ₹999\n"
        "Total: ₹521 (under ₹600)"
    )
    fixed = _ground_reply_prices(raw, dishes)
    assert "- Masala Dosa (Large) — ₹341" in fixed
    assert "- Masala Dosa — ₹180" in fixed
    assert "Total: ₹521 (under ₹600)" in fixed


def test_compact_menu_uses_explicit_price_and_diet_keys():
    out = _compact_tool_result_for_llm(
        "get_menu",
        {
            "ok": True,
            "restaurant": {"id": "R001", "name": "Test"},
            "dishes": [
                {
                    "id": "D0001",
                    "name": "Jain Dal",
                    "price": 199.0,
                    "spice_level": 1,
                    "veg_type": "veg",
                    "jain_friendly": True,
                    "estimated_eta_minutes": 25,
                    "eligible_for_user": True,
                }
            ],
        },
    )
    d = out["dishes"][0]
    assert d["price"] == 199.0
    assert d["veg_type"] == "veg"
    assert d["jain_friendly"] is True
    assert "p" not in d
