"""Regression tests for curly apostrophe handling, /chat/stream card filtering, and veg_only get_menu."""

from __future__ import annotations

import json

from app.agent import genie as genie_mod
from app.agent.genie import _extract_chat_diet, _filter_dish_cards
from app.agent.llm_provider import LLMResult
from app.database import SessionLocal
from app.models.entities import User
from app.services import commerce

CURLY_PROMPT = "order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I\u2019m vegetarian"
ALLERGY_LINE = "Sides like chutney may contain it. Please confirm with the restaurant."


def _parse_done_event(sse_text: str) -> dict:
    cur_event = None
    done_payload = None
    for line in sse_text.splitlines():
        if line.startswith("event: "):
            cur_event = line[7:].strip()
        elif line.startswith("data: ") and cur_event == "done":
            done_payload = json.loads(line[6:])
    assert done_payload is not None, f"Missing SSE done event. Tail: {sse_text[-400:]}"
    return done_payload


def test_extract_chat_diet_handles_curly_apostrophe():
    assert _extract_chat_diet("I\u2019m vegetarian") == "veg"
    assert _extract_chat_diet("I\u2018m jain") == "jain"
    assert _extract_chat_diet("I'm eggetarian") == "eggetarian"


def test_filter_dish_cards_enforces_diet_allergen_budget_eta_and_exclusions():
    raw_dishes = [
        {"id": "OK1", "name": "Pani Puri (Regular)", "veg_type": "veg", "allergens": ["gluten"], "price": 92.0, "estimated_eta_minutes": 27},
        {"id": "NV1", "name": "Chicken Kathi Roll (Regular)", "veg_type": "nonveg", "allergens": ["gluten", "egg"], "price": 92.0, "estimated_eta_minutes": 27},
        {"id": "ALG", "name": "Peanut Chaat", "veg_type": "veg", "allergens": ["peanut"], "price": 90.0, "estimated_eta_minutes": 20},
        {"id": "EXP", "name": "Mysore Masala Dosa (Regular)", "veg_type": "veg", "allergens": [], "price": 272.0, "estimated_eta_minutes": 24},
        {"id": "SLW", "name": "Pav Bhaji (Large)", "veg_type": "veg", "allergens": [], "price": 92.0, "estimated_eta_minutes": 40},
        {"id": "EXC", "name": "Mushroom Masala", "veg_type": "veg", "allergens": [], "price": 120.0, "estimated_eta_minutes": 22},
    ]
    kept = _filter_dish_cards(
        raw_dishes,
        diet="veg",
        allergens=["peanut"],
        max_total=300.0,
        max_eta_minutes=30,
        exclude_terms=["mushroom"],
    )
    assert [d["id"] for d in kept] == ["OK1"]


def test_chat_stream_curly_apostrophe_gemini_filters_all_dish_cards_and_syncs_prefs(client, make_eval_headers, monkeypatch):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=500)

    def _fake_llm(*, system_prompt, messages, tools, execute_tool):
        # Gemini calls get_menu with veg_only=True (just like observed in production)
        execute_tool("get_menu", {"restaurant_id": "R109", "min_spice": 3, "max_total": 300.0, "max_eta_minutes": 30, "veg_only": True})
        # Also simulate Gemini calling get_menu without veg_only -> must STILL strip Chicken Kathi Roll
        execute_tool("get_menu", {"restaurant_id": "R109", "min_spice": 3})
        return LLMResult(
            content="Based on your vegetarian diet and peanut allergy, Urban Junction 109 has Pani Puri (Regular) at ₹92 (₹131.60 total, 27 min ETA).",
            provider="gemini",
            model="gemini-flash-lite-latest",
        )

    monkeypatch.setattr(genie_mod, "call_configured_llm", _fake_llm)

    with client.stream("POST", "/api/agent/chat/stream", headers=headers, json={"message": CURLY_PROMPT}) as r:
        assert r.status_code == 200
        body = "".join(r.iter_text())

    done = _parse_done_event(body)
    assert done["updated_user"]["diet"] == "veg"
    assert "peanut" in done["updated_user"]["allergens"]
    assert done["active_budget"] == 300.0
    assert ALLERGY_LINE in done["reply"]

    prof = client.get("/api/profile", headers=headers).json()
    assert prof["diet"] == "veg"
    assert "peanut" in prof["allergens"]

    for d in done["recommended_dishes"]:
        assert d["veg_type"] in {"veg", "jain"}
        assert "chicken" not in d["name"].lower()
        assert commerce.compute_payable_total(float(d["price"])) <= 300.0 + 1e-6
        assert (d.get("estimated_eta_minutes") or 999) <= 30


def test_chat_stream_curly_apostrophe_local_path_filters_all_dish_cards(client, make_eval_headers, monkeypatch):
    monkeypatch.setattr(
        genie_mod,
        "call_configured_llm",
        lambda **kwargs: (_ for _ in ()).throw(genie_mod.LLMProviderError("gemini", "forced_local", "test")),
    )
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=500)

    with client.stream("POST", "/api/agent/chat/stream", headers=headers, json={"message": CURLY_PROMPT}) as r:
        assert r.status_code == 200
        body = "".join(r.iter_text())

    done = _parse_done_event(body)
    assert done["updated_user"]["diet"] == "veg"
    assert "peanut" in done["updated_user"]["allergens"]
    assert done["active_budget"] == 300.0
    assert ALLERGY_LINE in done["reply"]
    assert all(d["veg_type"] in {"veg", "jain"} and "chicken" not in d["name"].lower() for d in done["recommended_dishes"])
    assert all(commerce.compute_payable_total(float(d["price"])) <= 300.0 + 1e-6 for d in done["recommended_dishes"])
    assert all((d.get("estimated_eta_minutes") or 999) <= 30 for d in done["recommended_dishes"])


def test_commerce_get_menu_veg_only_excludes_chicken_kathi_roll(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="nonveg", allergens=[], city="Bengaluru", budget=500)
    prof = client.get("/api/profile", headers=headers).json()
    with SessionLocal() as db:
        user = db.get(User, prof["id"])
        menu = commerce.get_menu(db, user, "R109", veg_only=True, max_total=300.0, max_eta_minutes=30)
        assert all(d.veg_type in {"veg", "jain"} for d in menu.dishes)
        assert all("chicken" not in d.name.lower() for d in menu.dishes)
        assert any(d.id == "D2707" for d in menu.dishes)
