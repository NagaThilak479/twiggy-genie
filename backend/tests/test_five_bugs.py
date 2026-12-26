"""TDD tests for Part 1: 5 general-case bugs in Genie conversational handling."""

from __future__ import annotations

from app.database import SessionLocal
from app.models.entities import Dish, Restaurant
from sqlalchemy import select


def test_bug1_named_item_quantity_update_changes_dosa_to_3(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=1500)

    # First ensure there is an open masala dosa in Bengaluru
    r1 = client.post("/api/agent/chat", headers=headers, json={"message": "I want 2 masala dosa"})
    assert r1.status_code == 200
    sess_id = r1.json()["session_id"]

    cart1 = client.get("/api/cart", headers=headers).json()
    dosa1 = [i for i in cart1["items"] if "dosa" in i["dish_name"].lower()]
    assert dosa1 and dosa1[0]["quantity"] == 2, f"Expected 2 masala dosa after turn 1, got {cart1['items']}"

    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "actually make the dosa 3", "session_id": sess_id},
    )
    assert r2.status_code == 200
    cart2 = client.get("/api/cart", headers=headers).json()
    dosa2 = [i for i in cart2["items"] if "dosa" in i["dish_name"].lower()]
    assert dosa2 and dosa2[0]["quantity"] == 3, f"Expected dosa qty updated to 3, got {cart2['items']}"


def test_bug1_named_item_quantity_update_works_for_non_last_item(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=3000)

    with SessionLocal() as db:
        rest = db.scalar(
            select(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
            .limit(1)
        )
        assert rest is not None
        dishes = db.scalars(
            select(Dish).where(Dish.restaurant_id == rest.id, Dish.veg_type == "veg").limit(20)
        ).all()
        d1 = dishes[0]
        base1 = d1.name.lower().split("(")[0].strip()
        d2 = next(d for d in dishes[1:] if d.name.lower().split("(")[0].strip() != base1)

    client.post("/api/cart/items", headers=headers, json={"dish_id": d1.id, "quantity": 1})
    client.post("/api/cart/items", headers=headers, json={"dish_id": d2.id, "quantity": 1})

    r = client.post("/api/agent/chat", headers=headers, json={"message": f"change the {base1} to 4"})
    assert r.status_code == 200
    cart = client.get("/api/cart", headers=headers).json()
    row1 = next(i for i in cart["items"] if i["dish_id"] == d1.id)
    row2 = next(i for i in cart["items"] if i["dish_id"] == d2.id)
    assert row1["quantity"] == 4, f"Expected {base1} updated to 4, got {cart['items']}"
    assert row2["quantity"] == 1, f"Other cart item must stay at 1, got {cart['items']}"


def test_bug2_negated_order_lists_open_restaurants_without_mutating_cart(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=500)

    r = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "don't order anything, just tell me which restaurants are open now"},
    )
    assert r.status_code == 200
    data = r.json()

    cart = client.get("/api/cart", headers=headers).json()
    assert cart["item_count"] == 0, f"Must NOT mutate cart on negated order, got {cart}"
    assert data.get("recommended_restaurants"), f"Expected open restaurants returned, got reply={data['reply']!r}"
    assert all(rest.get("is_open") for rest in data["recommended_restaurants"])
    assert all(rest.get("city") == "Bengaluru" for rest in data["recommended_restaurants"])


def test_bug3_hinglish_quick_spicy_budget_exclusion_no_filler_query(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=500)

    r = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "mujhe jaldi kuch teekha khana hai 250 ke andar, chicken nahi chahiye"},
    )
    assert r.status_code == 200
    data = r.json()

    # Must NEVER search filler words like 'mujhe', 'jaldi', 'khana', 'hai'
    sr_calls = [t for t in data.get("tool_trace", []) if t["tool"] == "search_restaurants"]
    assert sr_calls, f"Expected search_restaurants call, got trace={data.get('tool_trace')}"
    for call in sr_calls:
        q = str(call["arguments"].get("query") or "").lower()
        for filler in ("mujhe", "jaldi", "kuch", "teekha", "khana", "hai", "andar", "chahiye", "nahi"):
            assert filler not in q.split(), f"Filler word {filler!r} leaked into search query {q!r}"
        assert call["arguments"].get("min_spice") is not None and call["arguments"]["min_spice"] >= 3, (
            f"Expected spicy filter (min_spice>=3), got {call['arguments']}"
        )
        assert call["arguments"].get("max_eta_minutes") is not None and call["arguments"]["max_eta_minutes"] <= 30, (
            f"Expected quick ETA filter (<=30 min), got {call['arguments']}"
        )
        budget_cap = call["arguments"].get("max_total")
        if budget_cap is None:
            budget_cap = call["arguments"].get("max_price")
        assert budget_cap is not None and budget_cap <= 250, (
            f"Expected budget cap <=250, got {call['arguments']}"
        )
        assert "chicken" in str(call["arguments"].get("exclude") or "").lower(), (
            f"Expected chicken exclusion passed to search_restaurants, got {call['arguments']}"
        )

    for dish in data.get("recommended_dishes") or []:
        assert "chicken" not in dish["name"].lower(), f"Excluded chicken dish returned: {dish['name']}"


def test_bug4_recall_stated_allergies_from_session(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=500)

    r1 = client.post("/api/agent/chat", headers=headers, json={"message": "I am allergic to dairy and peanuts"})
    assert r1.status_code == 200
    sess_id = r1.json()["session_id"]

    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "what did I just say I was allergic to?", "session_id": sess_id},
    )
    assert r2.status_code == 200
    data = r2.json()
    reply_low = data["reply"].lower()
    assert "dairy" in reply_low and "peanut" in reply_low, f"Expected dairy & peanut recalled, got {data['reply']!r}"
    assert data["tool_trace"] == [], f"Allergy recall must not trigger search tools, got {data['tool_trace']}"


def test_bug5_something_nice_asks_clarifying_question(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=500)

    r = client.post("/api/agent/chat", headers=headers, json={"message": "something nice"})
    assert r.status_code == 200
    data = r.json()
    assert data["needs_clarification"] is True
    assert "?" in data["reply"], f"Expected a clarifying question, got {data['reply']!r}"
    assert client.get("/api/cart", headers=headers).json()["item_count"] == 0
