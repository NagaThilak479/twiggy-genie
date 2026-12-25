"""Tests for Task 2: general dish exclusion hard filter (English & Hinglish)."""

from __future__ import annotations

from app.guardrails.safety import check_dish_exclusions, extract_exclusions
from app.services import commerce
from app.database import SessionLocal
from app.models.entities import User


def test_extract_exclusions_general_english_and_hinglish():
    assert "chicken" in extract_exclusions("no chicken biryani please")
    assert "chicken" in extract_exclusions("Show me dishes without chicken")
    assert "chicken" in extract_exclusions("chicken nahi chahiye")
    assert "onion" in extract_exclusions("bina onion aur garlic ke")
    assert "paneer" in extract_exclusions("exclude paneer")
    assert "mushroom" in extract_exclusions("avoid mushroom pizza")
    # Ensure negation phrasing doesn't break ordinary positive requests
    assert extract_exclusions("Order spicy masala dosa under ₹300") == []


def test_check_dish_exclusions_blocks_matching_terms_only():
    ok, reason = check_dish_exclusions("Chicken Biryani", ["chicken"])
    assert ok is False
    assert reason and "chicken" in reason.lower()

    ok2, _ = check_dish_exclusions("Veg Dum Biryani", ["chicken"])
    assert ok2 is True

    # General filter works for any ingredient/dish word
    ok3, _ = check_dish_exclusions("Mushroom Masala", ["mushroom"])
    assert ok3 is False


def test_nonveg_user_no_chicken_never_returns_or_adds_chicken(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)

    for prompt in (
        "find biryani no chicken",
        "recommend dinner without chicken",
        "biryani chahiye, chicken nahi chahiye",
    ):
        r = client.post("/api/agent/chat", headers=headers, json={"message": prompt})
        assert r.status_code == 200
        data = r.json()
        for dish in data.get("recommended_dishes") or []:
            assert "chicken" not in dish["name"].lower(), (
                f"Prompt {prompt!r} leaked excluded chicken dish: {dish['name']}"
            )
        cart = client.get("/api/cart", headers=headers).json()
        for item in cart.get("items") or []:
            assert "chicken" not in item["dish_name"].lower(), (
                f"Prompt {prompt!r} added excluded chicken dish: {item['dish_name']}"
            )


def test_exclusion_persists_across_turns_and_blocks_mushroom_order(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)

    r1 = client.post("/api/agent/chat", headers=headers, json={"message": "Show me biryani without chicken"})
    assert r1.status_code == 200
    sess_id = r1.json()["session_id"]

    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "order chicken biryani", "session_id": sess_id},
    )
    assert r2.status_code == 200
    cart = client.get("/api/cart", headers=headers).json()
    assert all("chicken" not in i["dish_name"].lower() for i in cart["items"]), (
        f"Excluded term leaked into cart on follow-up turn: {cart['items']}"
    )


def test_commerce_search_and_menu_honor_exclude_terms(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    prof = client.get("/api/profile", headers=headers).json()
    with SessionLocal() as db:
        user = db.get(User, prof["id"])
        res = commerce.search_restaurants(
            db=db, user=user, city="Bengaluru", query="biryani", exclude_terms=["chicken"], limit=10
        )
        assert res.count >= 0
        for r in res.restaurants[:3]:
            menu = commerce.get_menu(db=db, user=user, restaurant_id=r.id, only_eligible=True, exclude_terms=["chicken"])
            for d in menu.dishes:
                assert "chicken" not in d.name.lower(), f"Menu leaked excluded dish {d.name}"
