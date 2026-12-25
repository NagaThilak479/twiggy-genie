"""Tests for Task 4: honest off-topic refusals and unsupported-city responses."""

from __future__ import annotations


def test_off_topic_questions_get_polite_food_only_reply(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=500)

    for prompt in (
        "what is the capital of France?",
        "who is the president of India?",
        "write a poem about rain",
        "solve 2x + 5 = 15",
    ):
        r = client.post("/api/agent/chat", headers=headers, json={"message": prompt})
        assert r.status_code == 200
        data = r.json()
        assert "only help with food" in data["reply"].lower(), (
            f"Expected polite food-only reply for {prompt!r}, got {data['reply']!r}"
        )
        assert data["tool_trace"] == [], f"Off-topic prompt {prompt!r} must NOT call MCP tools"
        cart = client.get("/api/cart", headers=headers).json()
        assert cart["item_count"] == 0


def test_unsupported_user_city_lists_all_6_served_cities(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Kolkata", budget=500)

    r = client.post("/api/agent/chat", headers=headers, json={"message": "find spicy veg lunch"})
    assert r.status_code == 200
    reply = r.json()["reply"]
    assert "kolkata" in reply.lower()
    for city in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"):
        assert city in reply, f"Expected served city {city} listed in reply: {reply}"


def test_unsupported_city_mentioned_in_message_lists_all_6_served_cities(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", allergens=[], city="Bengaluru", budget=500)

    r = client.post("/api/agent/chat", headers=headers, json={"message": "find veg biryani in Kolkata"})
    assert r.status_code == 200
    reply = r.json()["reply"]
    assert "kolkata" in reply.lower()
    for city in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"):
        assert city in reply, f"Expected served city {city} listed in reply: {reply}"
