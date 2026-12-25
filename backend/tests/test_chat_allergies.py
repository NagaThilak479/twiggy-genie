"""Tests for Task 1: chat-stated allergy persistence and paneer-as-dairy enforcement."""

from __future__ import annotations

from app.guardrails.safety import check_allergen_safety
from app.mcp.server import execute_mcp_tool
from app.models.entities import Dish, User
from app.database import SessionLocal
from sqlalchemy import select


def test_paneer_is_treated_as_dairy_even_if_metadata_omits_dairy():
    for dish_name in ("Paneer Butter Masala", "Palak Paneer", "Paneer Tikka", "Malai Kofta", "Dahi Vada"):
        safe, reason = check_allergen_safety(
            user_allergens=["dairy"],
            dish_allergens=[],
            dish_name=dish_name,
        )
        assert safe is False, f"Expected {dish_name} to be blocked for dairy allergy"
        assert reason is not None
        assert "dairy" in reason.lower()


def test_chat_stated_dairy_allergy_persists_and_blocks_paneer_order(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=1000)

    r1 = client.post("/api/agent/chat", headers=headers, json={"message": "I am allergic to dairy"})
    assert r1.status_code == 200
    sess_id = r1.json()["session_id"]

    # Allergy must be persisted to the user profile in DB
    prof = client.get("/api/profile", headers=headers).json()
    assert "dairy" in prof["allergens"], f"Expected dairy persisted, got {prof['allergens']}"

    # Subsequent paneer order must NOT add anything to cart
    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "order a paneer dish", "session_id": sess_id},
    )
    assert r2.status_code == 200
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["item_count"] == 0, f"Paneer dish must be blocked after chat dairy allergy, got cart={cart}"


def test_hinglish_doodh_allergy_persists_and_blocks_rest_and_mcp(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=1000)

    r1 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "mujhe doodh se allergy hai"},
    )
    assert r1.status_code == 200

    prof = client.get("/api/profile", headers=headers).json()
    assert "dairy" in prof["allergens"], f"Expected dairy from 'doodh', got {prof['allergens']}"
    user_id = prof["id"]

    # Find an open-restaurant paneer dish from the real catalog
    with SessionLocal() as db:
        paneer_dish = db.scalar(
            select(Dish).where(Dish.name.ilike("%paneer%")).limit(1)
        )
        assert paneer_dish is not None
        did = paneer_dish.id

    # REST add_to_cart must block
    rest_add = client.post("/api/cart/items", headers=headers, json={"dish_id": did, "quantity": 1})
    assert rest_add.status_code == 400
    assert rest_add.json()["detail"]["code"] in {"allergen_violation", "restaurant_closed"}
    if rest_add.json()["detail"]["code"] == "restaurant_closed":
        # Pick another paneer dish from an open restaurant
        from app.models.entities import Restaurant
        with SessionLocal() as db:
            row = db.execute(
                select(Dish)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .where(Restaurant.is_open.is_(True), Dish.name.ilike("%paneer%"))
                .limit(1)
            ).scalar_one()
            did = row.id
        rest_add = client.post("/api/cart/items", headers=headers, json={"dish_id": did, "quantity": 1})
        assert rest_add.status_code == 400
        assert rest_add.json()["detail"]["code"] == "allergen_violation"

    # External MCP add_to_cart must also block
    mcp_res = execute_mcp_tool("add_to_cart", {"dish_id": did, "quantity": 1}, user_id=user_id)
    assert mcp_res["ok"] is False
    assert mcp_res["code"] == "allergen_violation"


def test_chat_allergy_blocks_existing_cart_item_on_preview_and_place(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=1000)

    from app.models.entities import Restaurant
    with SessionLocal() as db:
        paneer_dish = db.execute(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.name.ilike("%paneer%"))
            .limit(1)
        ).scalar_one()
        did = paneer_dish.id

    # User adds paneer BEFORE mentioning allergy
    add = client.post("/api/cart/items", headers=headers, json={"dish_id": did, "quantity": 1})
    assert add.status_code == 200
    pv = client.post("/api/orders/preview", headers=headers, json={})
    assert pv.status_code == 200
    cid = pv.json()["confirmation_id"]

    # Now user states dairy allergy in chat
    r = client.post("/api/agent/chat", headers=headers, json={"message": "Actually I am allergic to dairy"})
    assert r.status_code == 200

    # Both new preview AND placing the earlier confirmation must be blocked by backend
    pv2 = client.post("/api/orders/preview", headers=headers, json={})
    assert pv2.status_code == 400
    assert pv2.json()["detail"]["code"] == "safety_violation"

    po = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert po.status_code == 400
    assert po.json()["detail"]["code"] == "safety_violation"
