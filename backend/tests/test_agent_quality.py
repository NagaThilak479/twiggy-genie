"""Phase 1 — Targeted regression suite for Twiggy Genie Agent Quality."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.agent import llm_provider
from app.agent.genie import build_system_prompt
from app.agent.llm_provider import LLMProviderError
from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import Dish, OrderConfirmation, Restaurant, User


def _valid_open_veg_dish(city: str = "Bengaluru", max_price: float = 400.0) -> Dish:
    with SessionLocal() as db:
        candidates = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(
                Restaurant.is_open.is_(True),
                Restaurant.city == city,
                Dish.veg_type == "veg",
                Dish.price <= max_price,
            )
            .order_by(Dish.price.asc())
            .all()
        )
        for d in candidates:
            al = d.allergens
            if al is not None and not any("peanut" in str(x).lower() for x in al):
                db.expunge(d)
                return d
        raise AssertionError("No peanut-free open veg dish found")


def _other_open_veg_dish(exclude_rest_id: str) -> Dish:
    with SessionLocal() as db:
        d = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(
                Restaurant.is_open.is_(True),
                Restaurant.id != exclude_rest_id,
                Dish.veg_type == "veg",
            )
            .first()
        )
        assert d is not None
        db.expunge(d)
        return d


def test_multiturn_chennai_veg_budget_add_qty_remove_cheaper(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", allergens=["peanuts"], city="Chennai", budget=500)

    # 1. Discovery sets city/veg/budget context without mutating cart
    r1 = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Find me vegetarian restaurants in Chennai under ₹500."},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    sid = d1["session_id"]
    assert d1["cart"]["item_count"] == 0
    assert d1["active_order"] is None
    assert all(r["city"].lower() == "chennai" for r in d1["recommended_restaurants"])

    # 2. Follow-up preserves Chennai, veg, and ₹500 budget (no cart mutation)
    r2 = client.post("/api/agent/chat", headers=h, json={"message": "Show me something spicy.", "session_id": sid})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["cart"]["item_count"] == 0
    assert d2["active_order"] is None
    assert all(d["price"] <= 500 for d in d2["recommended_dishes"])

    # 3. Add a concrete catalog dish from the recommendation (or explicit ID from r2)
    pick_id = d2["recommended_dishes"][0]["id"]
    r3 = client.post("/api/agent/chat", headers=h, json={"message": f"Add {pick_id} to my cart", "session_id": sid})
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["cart"]["item_count"] == 1
    assert d3["cart"]["items"][0]["dish_id"] == pick_id
    assert d3["active_order"] is None

    # 4. "Actually make it two." updates quantity in context
    r4 = client.post("/api/agent/chat", headers=h, json={"message": "Actually make it two.", "session_id": sid})
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["cart"]["item_count"] == 2
    assert d4["active_order"] is None

    # 5. "Remove the previous item." removes it cleanly and leaves cart empty
    r5 = client.post("/api/agent/chat", headers=h, json={"message": "Remove the previous item.", "session_id": sid})
    assert r5.status_code == 200
    d5 = r5.json()
    assert d5["cart"]["item_count"] == 0
    assert d5["order_preview"] is None
    assert d5["active_order"] is None

    # 6. "Suggest something cheaper instead." is read-only & respects Chennai/veg/budget
    r6 = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Suggest something cheaper instead.", "session_id": sid},
    )
    assert r6.status_code == 200
    d6 = r6.json()
    assert d6["cart"]["item_count"] == 0
    assert d6["active_order"] is None
    assert d6["needs_clarification"] is True
    assert len(d6["recommended_dishes"]) > 0
    prices = [d["price"] for d in d6["recommended_dishes"]]
    assert prices == sorted(prices)
    assert all(p <= 500 for p in prices)


def test_clarifying_questions_for_ambiguous_and_bare_orders(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Chennai", budget=600)

    # "Get me something nice." -> clarify, no cart mutation
    r1 = client.post("/api/agent/chat", headers=h, json={"message": "Get me something nice."})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["needs_clarification"] is True
    assert d1["cart"]["item_count"] == 0
    assert d1["active_order"] is None

    # "Order biryani." -> multiple options exist, must clarify instead of silently adding
    r2 = client.post("/api/agent/chat", headers=h, json={"message": "Order biryani."})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["needs_clarification"] is True
    assert d2["cart"]["item_count"] == 0
    assert d2["active_order"] is None

    # "Make it cheaper." with an existing cart -> inspects cart, suggests strictly cheaper safe options, does NOT wipe cart
    dish = _valid_open_veg_dish(city="Chennai", max_price=450)
    with SessionLocal() as db:
        expensive = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Restaurant.city == "Chennai", Dish.veg_type == "veg")
            .order_by(Dish.price.desc())
            .first()
        )
        assert expensive is not None
        exp_id = expensive.id
        exp_price = expensive.price
    assert client.post("/api/cart/items", headers=h, json={"dish_id": exp_id, "quantity": 1}).status_code == 200

    r3 = client.post("/api/agent/chat", headers=h, json={"message": "Make it cheaper."})
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["needs_clarification"] is True
    # Original cart item must be preserved until user chooses!
    assert d3["cart"]["item_count"] == 1
    assert d3["cart"]["items"][0]["dish_id"] == exp_id
    assert all(d["price"] < exp_price for d in d3["recommended_dishes"])


def test_cart_modification_safety_and_validation_rollbacks(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", allergens=["peanuts"], city="Bengaluru", budget=2000)
    dish_a = _valid_open_veg_dish(city="Bengaluru", max_price=300)
    dish_other = _other_open_veg_dish(exclude_rest_id=dish_a.restaurant_id)

    # Add valid dish
    r1 = client.post("/api/agent/chat", headers=h, json={"message": f"Add {dish_a.id} to my cart"})
    assert r1.status_code == 200
    sid = r1.json()["session_id"]
    assert r1.json()["cart"]["item_count"] == 1

    # Increase quantity
    r_inc = client.post("/api/agent/chat", headers=h, json={"message": "Increase quantity", "session_id": sid})
    assert r_inc.status_code == 200
    assert r_inc.json()["cart"]["item_count"] == 2

    # Decrease quantity
    r_dec = client.post("/api/agent/chat", headers=h, json={"message": "Decrease quantity", "session_id": sid})
    assert r_dec.status_code == 200
    assert r_dec.json()["cart"]["item_count"] == 1

    # Invalid / hallucinated dish ID preserves cart
    r_bad = client.post("/api/agent/chat", headers=h, json={"message": "Add D9999 to my cart", "session_id": sid})
    assert r_bad.status_code == 200
    assert r_bad.json()["cart"]["item_count"] == 1
    assert r_bad.json()["cart"]["items"][0]["dish_id"] == dish_a.id

    # Cross-restaurant add without explicit replace preserves cart
    r_cross = client.post("/api/agent/chat", headers=h, json={"message": f"Add {dish_other.id} to my cart", "session_id": sid})
    assert r_cross.status_code == 200
    assert r_cross.json()["cart"]["item_count"] == 1
    assert r_cross.json()["cart"]["restaurant_id"] == dish_a.restaurant_id

    # Exceeding max quantity (50) preserves cart
    r_stock = client.post("/api/cart/items", headers=h, json={"dish_id": dish_a.id, "quantity": 50})
    assert r_stock.status_code == 400
    assert client.get("/api/cart", headers=h).json()["item_count"] == 1

    # Explicit clear cart works
    r_clr = client.post("/api/agent/chat", headers=h, json={"message": "Clear my cart", "session_id": sid})
    assert r_clr.status_code == 200
    assert r_clr.json()["cart"]["item_count"] == 0


def test_confirmation_rejection_quantity_change_and_token_security(client, make_eval_headers):
    h_a, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    h_b, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    dish = _valid_open_veg_dish(city="Bengaluru", max_price=250)

    # Preview via explicit add
    r1 = client.post("/api/agent/chat", headers=h_a, json={"message": f"Add {dish.id} to my cart"})
    assert r1.status_code == 200
    sid = r1.json()["session_id"]
    first_cid = r1.json()["order_preview"]["confirmation_id"]
    assert r1.json()["requires_confirmation"] is True
    assert r1.json()["active_order"] is None

    # "No, don't order." cancels pending preview & keeps cart intact
    r_no = client.post("/api/agent/chat", headers=h_a, json={"message": "No, don't order.", "session_id": sid})
    assert r_no.status_code == 200
    assert r_no.json()["active_order"] is None
    assert r_no.json()["cart"]["item_count"] == 1
    assert len(client.get("/api/orders", headers=h_a).json()) == 0

    # User B cannot use User A's confirmation ID
    r_cross = client.post("/api/orders", headers=h_b, json={"confirmation_id": first_cid})
    assert r_cross.status_code == 403

    # Change quantity before ordering invalidates old confirmation token snapshot
    r_qty = client.post(
        "/api/agent/chat",
        headers=h_a,
        json={"message": "Change the quantity to 2", "session_id": sid},
    )
    assert r_qty.status_code == 200
    assert r_qty.json()["cart"]["item_count"] == 2
    second_cid = r_qty.json()["order_preview"]["confirmation_id"]
    assert second_cid != first_cid
    # Old confirmation ID fails snapshot check
    assert client.post("/api/orders", headers=h_a, json={"confirmation_id": first_cid}).status_code == 409

    # Explicit confirmation places order once
    r_yes = client.post("/api/agent/chat", headers=h_a, json={"message": "Yes, confirm my order.", "session_id": sid})
    assert r_yes.status_code == 200
    assert r_yes.json()["active_order"] is not None
    assert r_yes.json()["active_order"]["status"] == "PLACED"

    # Reused confirmation ID rejected (409)
    assert client.post("/api/orders", headers=h_a, json={"confirmation_id": second_cid}).status_code == 409

    # Expired confirmation ID rejected (400)
    r_add2 = client.post("/api/cart/items", headers=h_a, json={"dish_id": dish.id, "quantity": 1})
    assert r_add2.status_code == 200
    prev_exp = client.post("/api/orders/preview", headers=h_a, json={}).json()
    with SessionLocal() as db:
        row = db.get(OrderConfirmation, prev_exp["confirmation_id"])
        row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=10)
        db.commit()
    assert client.post("/api/orders", headers=h_a, json={"confirmation_id": prev_exp["confirmation_id"]}).status_code == 400


def test_budget_not_silently_overridden_in_genie(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=200)
    with SessionLocal() as db:
        pricey = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.price > 250)
            .first()
        )
        assert pricey is not None
        pricey_id = pricey.id

    r = client.post("/api/agent/chat", headers=h, json={"message": f"Add {pricey_id} to my cart"})
    assert r.status_code == 200
    d = r.json()
    assert d["order_preview"] is None
    assert d["requires_confirmation"] is False
    assert "budget" in d["reply"].lower()
    assert d["active_order"] is None


def test_system_prompt_includes_cart_and_session_state():
    fake_user = User(
        id="usr_test",
        email="u@example.com",
        name="Test",
        password_hash="x",
        city="Chennai",
        diet="veg",
        allergens=["peanut"],
        budget=500.0,
    )
    prompt = build_system_prompt(
        fake_user,
        cart={
            "restaurant_name": "Dosa Hub",
            "total": 250.0,
            "items": [{"dish_id": "D0012", "dish_name": "Masala Dosa", "quantity": 1, "unit_price": 200}],
        },
        session_state={
            "city": "Chennai",
            "budget": 500,
            "pending_confirmation_id": "cfm_abc",
            "last_recommended_dishes": [{"id": "D0012", "name": "Masala Dosa", "price": 200}],
        },
    )
    assert "D0012" in prompt
    assert "Masala Dosa" in prompt
    assert "target_budget=₹500" in prompt
    assert "pending_confirmation=active" in prompt


def test_fallback_never_counted_as_gemini_and_never_retries_add_to_cart(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-unit-test")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    dish = _valid_open_veg_dish(city="Bengaluru", max_price=250)

    def mid_turn_boom(system_prompt, messages, tools, execute_tool):
        execute_tool("add_to_cart", {"dish_id": dish.id, "quantity": 1, "replace_cart": False})
        raise LLMProviderError(provider="gemini", reason="timeout", message="ReadTimeout")

    monkeypatch.setattr(llm_provider, "_run_gemini_loop", mid_turn_boom)
    try:
        h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
        r = client.post("/api/agent/chat", headers=h, json={"message": f"Add {dish.id} to my cart"})
        assert r.status_code == 200
        d = r.json()
        assert d["provider"].startswith("gemini_error")
        assert d["provider"] != "gemini:gemini-4-hydrogen"
        assert d["cart"]["item_count"] == 1  # NOT duplicated to 2!
        assert d["active_order"] is None
    finally:
        get_settings.cache_clear()
