"""Regression tests ensuring local_rule_engine never mutates cart on read-only discovery."""

from __future__ import annotations

from app.agent import llm_provider
from app.agent.genie import _extract_restaurant_name, _is_cart_mutation_intent
from app.agent.llm_provider import LLMProviderError
from app.config import get_settings

FORBIDDEN_ON_DISCOVERY = {"add_to_cart", "place_order", "cancel_order"}


def test_extract_restaurant_name_rejects_descriptive_phrases():
    assert _extract_restaurant_name("Find vegetarian restaurants in Chennai that offer affordable meals.") is None
    assert _extract_restaurant_name("Recommend places near me with good reviews") is None
    assert _extract_restaurant_name("Show restaurants that serve vegetarian food") is None
    assert _extract_restaurant_name("Order food from somewhere affordable") is None
    assert _extract_restaurant_name("Find spicy food at places with good reviews") is None

    # Legitimate restaurant mentions still extract cleanly
    assert _extract_restaurant_name("order from Spice House 7, whatever they recommend") == "Spice House 7"
    assert _extract_restaurant_name("order from Dosa House 41") == "Dosa House 41"
    assert _extract_restaurant_name("Show me the menu from R001") == "R001"
    assert _extract_restaurant_name("Get food at Chaat Hub 1 please") == "Chaat Hub 1"


def test_intent_classifier_separates_discovery_from_mutation():
    assert _is_cart_mutation_intent("Find vegetarian restaurants in Chennai that offer affordable meals.") is False
    assert _is_cart_mutation_intent("Recommend spicy restaurants near me with good reviews") is False
    assert _is_cart_mutation_intent("Show me the menu of R001") is False
    assert _is_cart_mutation_intent("List Jain options under 300") is False
    assert _is_cart_mutation_intent("Suggest something vegetarian without ordering") is False

    assert _is_cart_mutation_intent("Add D0001 to my cart") is True
    assert _is_cart_mutation_intent("Order something spicy under 350") is True
    assert _is_cart_mutation_intent("Order from Dosa House 41") is True
    assert _is_cart_mutation_intent("chicken biryani for two") is True


def test_restaurant_discovery_never_mutates_cart_or_misreads_phrase(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Chennai", budget=500)
    resp = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Find vegetarian restaurants in Chennai that offer affordable meals."},
    )
    assert resp.status_code == 200
    data = resp.json()
    tools = {t["tool"] for t in data["tool_trace"]}

    assert "offer affordable meals" not in data["reply"].lower()
    assert "search_restaurants" in tools
    assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
    assert "preview_order" not in tools
    assert data["cart"]["item_count"] == 0
    assert data["active_order"] is None
    assert data["requires_confirmation"] is False


def test_restaurant_recommendations_never_mutate_cart(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    resp = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "Recommend vegetarian restaurants near me with good reviews that serve vegetarian food"},
    )
    assert resp.status_code == 200
    data = resp.json()
    tools = {t["tool"] for t in data["tool_trace"]}

    assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
    assert "preview_order" not in tools
    assert data["cart"]["item_count"] == 0
    assert data["active_order"] is None
    assert len(client.get("/api/orders", headers=h).json()) == 0


def test_menu_browsing_uses_get_menu_without_cart_mutation(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    resp = client.post("/api/agent/chat", headers=h, json={"message": "Show me the menu from R001"})
    assert resp.status_code == 200
    data = resp.json()
    tools = {t["tool"] for t in data["tool_trace"]}

    assert "get_menu" in tools
    assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
    assert "preview_order" not in tools
    assert data["cart"]["item_count"] == 0
    assert data["active_order"] is None


def test_explicit_add_to_cart_still_works_without_auto_order(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)
    resp = client.post("/api/agent/chat", headers=h, json={"message": "Add D0001 to my cart"})
    assert resp.status_code == 200
    data = resp.json()
    tools = [t["tool"] for t in data["tool_trace"]]

    assert "add_to_cart" in tools
    assert "place_order" not in tools
    assert data["cart"]["item_count"] == 1
    assert data["active_order"] is None
    assert data["requires_confirmation"] is True


def test_ambiguous_mutation_requests_ask_clarification_without_mutating_cart(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Delhi", budget=500)
    for prompt in ["Add something to my cart", "Order it", "Add it to cart"]:
        resp = client.post("/api/agent/chat", headers=h, json={"message": prompt})
        assert resp.status_code == 200
        data = resp.json()
        tools = {t["tool"] for t in data["tool_trace"]}
        assert data["needs_clarification"] is True
        assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
        assert data["cart"]["item_count"] == 0
        assert data["active_order"] is None


def test_gemini_failure_falls_back_safely_without_mutating_cart_on_discovery(client, make_eval_headers, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key-not-real")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    get_settings.cache_clear()

    def failing_gemini(*args, **kwargs):
        raise LLMProviderError(provider="gemini", reason="http_503", status_code=503, message="Unavailable")

    monkeypatch.setattr(llm_provider, "_run_gemini_loop", failing_gemini)
    try:
        h, _ = make_eval_headers(diet="veg", city="Chennai", budget=500)
        resp = client.post(
            "/api/agent/chat",
            headers=h,
            json={"message": "Find vegetarian restaurants in Chennai that offer affordable meals."},
        )
        assert resp.status_code == 200
        data = resp.json()
        tools = {t["tool"] for t in data["tool_trace"]}

        assert data["provider"] == "local_rule_engine"
        assert data["requested_provider"] == "gemini"
        assert data["fallback_used"] is True
        assert data["fallback_reason"] == "http_503"
        assert "offer affordable meals" not in data["reply"].lower()
        assert tools.isdisjoint(FORBIDDEN_ON_DISCOVERY)
        assert "preview_order" not in tools
        assert data["cart"]["item_count"] == 0
        assert data["active_order"] is None
    finally:
        get_settings.cache_clear()
