"""Regression tests: place_order runs ONLY on clear standalone confirmations, never on cart-modifying replies."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.agent import genie as genie_mod
from app.agent.genie import _has_cart_modification_intent, _is_confirmation_message
from app.agent.llm_provider import LLMResult
from app.database import SessionLocal
from app.models.entities import Restaurant


def _pick_other_restaurant_dish(db, exclude_rest_id: str = "R109") -> tuple[str, str, str]:
    rests = (
        db.scalars(
            select(Restaurant)
            .options(joinedload(Restaurant.dishes))
            .where(
                Restaurant.city.ilike("Bengaluru"),
                Restaurant.is_open.is_(True),
                Restaurant.id != exclude_rest_id,
            )
            .order_by(Restaurant.id)
        )
        .unique()
        .all()
    )
    for r in rests:
        for d in r.dishes:
            if d.veg_type == "veg" and not d.allergens and d.price <= 220:
                return d.id, r.id, r.name
    raise AssertionError("No suitable other open Bengaluru veg dish found")


def test_is_confirmation_message_rejects_cart_modifications():
    for ok_msg in (
        "yes",
        "Yes, confirm order",
        "confirm",
        "place the order",
        "Yes, confirm high value order",
        "ok go ahead",
    ):
        assert _is_confirmation_message(ok_msg) is True, f"Expected confirmation: {ok_msg!r}"
        assert _has_cart_modification_intent(ok_msg) is False

    for bad_msg in (
        "yes add it, replace my cart",
        "yes, add masala dosa",
        "ok change quantity to 2",
        "confirm but remove the fries",
        "yes swap it for dosa",
        "yes, replace my cart",
        "yes, clear my cart",
        "yes, switch restaurant",
        "yes, make it two",
        "yes add it and place the order",
        "no, don't place it",
    ):
        assert _is_confirmation_message(bad_msg) is False, f"Must NOT confirm: {bad_msg!r}"


def test_local_yes_add_it_replace_my_cart_updates_cart_and_previews_without_placing(client, make_eval_headers, monkeypatch):
    monkeypatch.setattr(
        genie_mod,
        "call_configured_llm",
        lambda **kwargs: (_ for _ in ()).throw(genie_mod.LLMProviderError("gemini", "forced_local", "test")),
    )
    headers, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    with SessionLocal() as db:
        other_dish_id, other_rest_id, _ = _pick_other_restaurant_dish(db, exclude_rest_id="R109")

    # Seed existing cart & create an active preview from the other restaurant
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish_id, "quantity": 1}).status_code == 200
    prev1 = client.post("/api/orders/preview", headers=headers, json={})
    assert prev1.status_code == 200
    old_cid = prev1.json()["confirmation_id"]

    # Turn 1: Genie recommends a dish from R109 matching all constraints, keeping existing cart untouched
    r1 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    sid = d1["session_id"]
    assert d1["active_order"] is None
    assert d1["cart"]["restaurant_id"] == other_rest_id
    assert len(d1["recommended_dishes"]) >= 1
    target_dish_id = d1["recommended_dishes"][0]["id"]
    target_rest_id = d1["recommended_dishes"][0]["restaurant_id"]

    # Turn 2: "yes add it, replace my cart" -> MUST replace cart and preview, NEVER place
    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "yes add it, replace my cart", "session_id": sid},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["active_order"] is None, "Must NEVER place order on 'yes add it, replace my cart'"
    assert d2["cart"]["restaurant_id"] == target_rest_id
    assert d2["cart"]["items"][0]["dish_id"] == target_dish_id
    assert d2["order_preview"] is not None
    assert d2["order_preview"]["confirmation_id"] != old_cid
    assert d2["requires_confirmation"] is True
    assert client.get("/api/orders", headers=headers).json() == []

    # Turn 3: clear standalone confirmation -> NOW places the new order
    r3 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "place the order", "session_id": sid},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["active_order"] is not None
    assert d3["active_order"]["status"] == "PLACED"
    assert d3["active_order"]["restaurant_id"] == target_rest_id


def test_gemini_path_blocks_place_order_on_cart_modification_and_allows_preview(client, make_eval_headers, monkeypatch):
    headers, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    with SessionLocal() as db:
        other_dish_id, _, _ = _pick_other_restaurant_dish(db, exclude_rest_id="R109")

    assert client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish_id, "quantity": 1}).status_code == 200
    prev1 = client.post("/api/orders/preview", headers=headers, json={})
    assert prev1.status_code == 200
    old_cid = prev1.json()["confirmation_id"]

    captured: dict = {}

    def _fake_llm(*, system_prompt, messages, tools, execute_tool):
        captured["system_prompt"] = system_prompt
        # Model mistakenly tries to call place_order on "yes add it, replace my cart"
        captured["blocked_place"] = execute_tool("place_order", {"confirmation_id": old_cid})
        captured["add_replace"] = execute_tool("add_to_cart", {"dish_id": "D2707", "quantity": 1, "replace_cart": True})
        captured["new_preview"] = execute_tool("preview_order", {})
        return LLMResult(
            content="Replaced your cart with Pani Puri (Regular) and prepared a new preview. Say yes to confirm.",
            provider="gemini",
            model="gemini-flash-lite-latest",
        )

    monkeypatch.setattr(genie_mod, "call_configured_llm", _fake_llm)

    r = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "yes add it, replace my cart"},
    )
    assert r.status_code == 200
    data = r.json()

    assert "yes add it, replace my cart" in captured["system_prompt"]
    assert captured["blocked_place"]["ok"] is False
    assert captured["blocked_place"]["code"] == "confirmation_required"
    assert captured["add_replace"]["ok"] is True
    assert captured["new_preview"]["ok"] is True
    assert data["active_order"] is None
    assert data["order_preview"]["confirmation_id"] != old_cid
    assert data["cart"]["restaurant_id"] == "R109"
    assert client.get("/api/orders", headers=headers).json() == []
