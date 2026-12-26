"""Regression tests for payable-total budget, full delivery ETA, chat Preferences Active sync, and allergy disclaimer."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.agent import genie as genie_mod
from app.agent.llm_provider import LLMResult
from app.database import SessionLocal
from app.models.entities import Dish, Restaurant, User
from app.services import commerce
from app.services.eta import estimate_eta, get_user_coordinates

EXACT_PROMPT = "order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"
ALLERGY_LINE = "Sides like chutney may contain it. Please confirm with the restaurant."


def _pick_other_restaurant_dish(db, exclude_rest_id: str = "R109") -> tuple[str, str, str]:
    """Return (dish_id, restaurant_id, restaurant_name) from an open Bengaluru restaurant != exclude_rest_id."""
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
            if d.veg_type == "veg" and not d.allergens:
                return d.id, r.id, r.name
    raise AssertionError("No suitable other open Bengaluru restaurant dish found in dataset")


def test_local_exact_prompt_with_existing_cart_from_another_restaurant(client, make_eval_headers, monkeypatch):
    # Force deterministic local engine path
    monkeypatch.setattr(
        genie_mod,
        "call_configured_llm",
        lambda **kwargs: (_ for _ in ()).throw(genie_mod.LLMProviderError("gemini", "forced_local", "test")),
    )

    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=1500)
    with SessionLocal() as db:
        other_dish_id, other_rest_id, other_rest_name = _pick_other_restaurant_dish(db, exclude_rest_id="R109")

    # Seed an existing cart item from another restaurant
    add = client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish_id, "quantity": 1})
    assert add.status_code == 200
    assert add.json()["restaurant_id"] == other_rest_id

    r = client.post("/api/agent/chat", headers=headers, json={"message": EXACT_PROMPT})
    assert r.status_code == 200
    data = r.json()

    # 1. Constraints said in chat (veg, peanut, budget) persist/return for "Preferences Active"
    prof = client.get("/api/profile", headers=headers).json()
    assert prof["diet"] == "veg"
    assert "peanut" in prof["allergens"]
    assert data["updated_user"]["diet"] == "veg"
    assert "peanut" in data["updated_user"]["allergens"]
    assert data["active_budget"] == 300.0
    # Default profile budget stays untouched so unrelated follow-up turns aren't silently broken
    assert prof["budget"] == 1500.0

    # 2. Recommended dishes MUST fit payable total <= ₹300 (incl. GST + delivery) AND full ETA <= 30 min
    for d in data["recommended_dishes"]:
        total = commerce.compute_payable_total(float(d["price"]))
        assert total <= 300.0 + 1e-6, f"Dish {d['name']} payable total ₹{total:.2f} exceeds ₹300"
        assert (d.get("estimated_eta_minutes") or 999) <= 30, (
            f"Dish {d['name']} full ETA {d.get('estimated_eta_minutes')} min exceeds 30 min"
        )
        assert d["id"] != "D2114"  # ₹272 dish -> ₹320.60 payable total must never appear

    # 3. Existing cart from the other restaurant MUST remain preserved untouched
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["restaurant_id"] == other_rest_id
    assert cart["restaurant_name"] == other_rest_name
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_id"] == other_dish_id
    assert data["active_order"] is None

    # 4. Allergy disclaimer line MUST be present
    assert ALLERGY_LINE in data["reply"]


def test_gemini_path_enforces_payable_budget_and_full_eta_with_other_cart(client, make_eval_headers, monkeypatch):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=1500)
    with SessionLocal() as db:
        other_dish_id, other_rest_id, _ = _pick_other_restaurant_dish(db, exclude_rest_id="R109")
        # Locate a dish whose prep_minutes <= 30 but FULL delivery ETA > 30 and total <= 300
        slow_dish = db.get(Dish, "D2714")  # Pav Bhaji (Large) at R109: ₹92 / ₹131.60 total, prep 25, ETA 40
        assert slow_dish is not None
        r109 = db.get(Restaurant, slow_dish.restaurant_id)
        u_lat, u_lng = get_user_coordinates(None, None, "Bengaluru")
        slow_eta = estimate_eta(r109.lat, r109.lng, u_lat, u_lng, slow_dish.prep_minutes).eta_minutes
        assert slow_dish.prep_minutes <= 30 and slow_eta > 30

    assert client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish_id, "quantity": 1}).status_code == 200

    captured: dict = {}

    def _fake_llm(*, system_prompt, messages, tools, execute_tool):
        captured["system_prompt"] = system_prompt
        # Gemini tries loose max_price=300; genie._run_tool must convert it to max_total=300 & max_eta_minutes=30
        captured["search"] = execute_tool("search_restaurants", {"city": "Bengaluru", "max_price": 300, "veg_only": True})
        captured["menu_r085"] = execute_tool("get_menu", {"restaurant_id": "R085", "only_eligible": True})
        # Gemini tries adding ₹272 dish (₹320.60 payable total) -> must be blocked
        captured["add_272"] = execute_tool("add_to_cart", {"dish_id": "D2114", "quantity": 1})
        # Gemini tries adding dish with prep<=30 but full ETA>30 -> must be blocked
        captured["add_slow"] = execute_tool("add_to_cart", {"dish_id": "D2714", "quantity": 1})
        return LLMResult(
            content="The only dish fitting under ₹300 total and 30 min ETA is Pani Puri (Regular) at ₹92 (₹131.60 total).",
            provider="gemini",
            model="gemini-flash-lite-latest",
        )

    monkeypatch.setattr(genie_mod, "call_configured_llm", _fake_llm)

    r = client.post("/api/agent/chat", headers=headers, json={"message": EXACT_PROMPT})
    assert r.status_code == 200
    data = r.json()

    assert "FINAL PAYABLE TOTAL" in captured["system_prompt"]
    assert captured["search"]["applied_filters"]["max_total"] == 300.0
    assert captured["search"]["applied_filters"]["max_eta_minutes"] == 30
    assert all(d["id"] != "D2114" for d in captured["menu_r085"]["dishes"])
    assert captured["add_272"]["ok"] is False
    assert captured["add_272"]["code"] == "budget_exceeded"
    assert "320.60" in captured["add_272"]["error"]
    assert captured["add_slow"]["ok"] is False
    assert captured["add_slow"]["code"] == "eta_exceeded"
    assert data["updated_user"]["diet"] == "veg"
    assert "peanut" in data["updated_user"]["allergens"]
    assert data["active_budget"] == 300.0
    assert ALLERGY_LINE in data["reply"]

    # Existing cart from other restaurant stayed intact
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["restaurant_id"] == other_rest_id
    assert cart["item_count"] == 1


def test_none_fit_under_tight_budget_reports_cheapest_payable_total(client, make_eval_headers, monkeypatch):
    monkeypatch.setattr(
        genie_mod,
        "call_configured_llm",
        lambda **kwargs: (_ for _ in ()).throw(genie_mod.LLMProviderError("gemini", "forced_local", "test")),
    )
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=1500)
    with SessionLocal() as db:
        other_dish_id, other_rest_id, _ = _pick_other_restaurant_dish(db, exclude_rest_id="R109")
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish_id, "quantity": 1}).status_code == 200

    prompt = "order something spicy under ₹100 that arrives in 30 minutes, no peanuts, I'm vegetarian"
    r = client.post("/api/agent/chat", headers=headers, json={"message": prompt})
    assert r.status_code == 200
    data = r.json()

    assert data["recommended_dishes"] == []
    assert "131.60" in data["reply"]  # Cheapest safe spicy option: ₹92 + ₹4.60 GST + ₹35 = ₹131.60
    assert ALLERGY_LINE in data["reply"]
    assert data["active_budget"] == 100.0
    # Existing cart untouched
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["restaurant_id"] == other_rest_id
    assert cart["item_count"] == 1


def test_commerce_get_menu_filters_max_total_and_full_eta(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)
    prof = client.get("/api/profile", headers=headers).json()
    with SessionLocal() as db:
        user = db.get(User, prof["id"])
        menu_r085 = commerce.get_menu(db, user, "R085", only_eligible=True, max_total=300.0, max_eta_minutes=30)
        assert all(d.id != "D2114" for d in menu_r085.dishes)
        for d in menu_r085.dishes:
            assert d.estimated_total is not None and d.estimated_total <= 300.0 + 1e-6
            assert d.estimated_eta_minutes is not None and d.estimated_eta_minutes <= 30

        menu_r109 = commerce.get_menu(db, user, "R109", only_eligible=True, max_total=300.0, max_eta_minutes=30)
        assert all(d.id != "D2714" for d in menu_r109.dishes)  # prep 25, full ETA 40 > 30
        assert all((d.estimated_eta_minutes or 999) <= 30 for d in menu_r109.dishes)


def test_allergy_disclaimer_only_when_allergy_active(client, make_eval_headers, monkeypatch):
    monkeypatch.setattr(
        genie_mod,
        "call_configured_llm",
        lambda **kwargs: (_ for _ in ()).throw(genie_mod.LLMProviderError("gemini", "forced_local", "test")),
    )
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=1000)
    r_no_alg = client.post("/api/agent/chat", headers=headers, json={"message": "something nice"})
    assert r_no_alg.status_code == 200
    assert ALLERGY_LINE not in r_no_alg.json()["reply"]

    r_with_alg = client.post("/api/agent/chat", headers=headers, json={"message": EXACT_PROMPT})
    assert r_with_alg.status_code == 200
    assert r_with_alg.json()["reply"].count(ALLERGY_LINE) == 1
