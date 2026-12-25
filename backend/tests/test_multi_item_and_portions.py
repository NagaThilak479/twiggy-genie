"""Tests for Task 3: multi-item order parsing and group portion clarification."""

from __future__ import annotations

from app.database import SessionLocal
from app.models.entities import Dish, Restaurant
from sqlalchemy import select


def test_group_order_biryani_for_four_asks_portions_instead_of_adding_one(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=2000)

    r = client.post("/api/agent/chat", headers=headers, json={"message": "biryani for four"})
    assert r.status_code == 200
    data = r.json()

    cart = client.get("/api/cart", headers=headers).json()
    assert cart["item_count"] == 0, f"Must NOT silently add 1 for 'biryani for four', got cart={cart}"
    assert data["needs_clarification"] is True
    assert any(w in data["reply"].lower() for w in ("portion", "how many", "plate", "quantit"))


def test_group_order_for_5_people_asks_portions(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Chennai", budget=2000)

    r = client.post("/api/agent/chat", headers=headers, json={"message": "order dosa for 5 people"})
    assert r.status_code == 200
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["item_count"] == 0, f"Must ask portions for 'for 5 people', got {cart}"
    assert r.json()["needs_clarification"] is True


def test_multi_item_order_adds_available_and_reports_unavailable(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=2000)

    # 'masala dosa' exists in catalog; 'filter coffee' has 0 dishes in the 3,000-dish dataset
    r = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "2 masala dosa and 1 filter coffee"},
    )
    assert r.status_code == 200
    data = r.json()
    cart = client.get("/api/cart", headers=headers).json()

    dosa_items = [i for i in cart["items"] if "dosa" in i["dish_name"].lower()]
    assert dosa_items and sum(i["quantity"] for i in dosa_items) == 2, (
        f"Expected 2 masala dosa in cart, got {cart['items']}"
    )
    assert "filter coffee" in data["reply"].lower() or "coffee" in data["reply"].lower()
    assert any(w in data["reply"].lower() for w in ("not available", "isn't available", "unavailable", "couldn't find"))


def test_multi_item_same_restaurant_adds_both_with_exact_quantities(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=3000)

    # Pick two genuinely distinct safe veg dishes from the SAME open Bengaluru restaurant
    with SessionLocal() as db:
        rest = db.scalar(
            select(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
            .limit(1)
        )
        assert rest is not None
        dishes = db.scalars(
            select(Dish)
            .where(Dish.restaurant_id == rest.id, Dish.veg_type == "veg")
            .limit(20)
        ).all()
        # Choose two dishes with distinct base words
        d1 = dishes[0]
        base1 = d1.name.lower().split("(")[0].strip()
        d2 = next(d for d in dishes[1:] if d.name.lower().split("(")[0].strip() != base1)
        base2 = d2.name.lower().split("(")[0].strip()
        rname = rest.name

    msg = f"add 2 {base1} and 1 {base2} from {rname}"
    r = client.post("/api/agent/chat", headers=headers, json={"message": msg})
    assert r.status_code == 200
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["item_count"] == 3, f"Expected 3 total items (2 + 1) from {msg!r}, got {cart['items']}"
    qty_1 = sum(i["quantity"] for i in cart["items"] if base1 in i["dish_name"].lower())
    qty_2 = sum(i["quantity"] for i in cart["items"] if base2 in i["dish_name"].lower())
    assert qty_1 == 2, f"Expected 2 of {base1}, got {qty_1} ({cart['items']})"
    assert qty_2 == 1, f"Expected 1 of {base2}, got {qty_2} ({cart['items']})"
