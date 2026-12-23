"""M4: Genie conversational AI agent multi-turn, clarification, confirmation & streaming tests."""

from __future__ import annotations


def test_genie_multi_turn_order_modify_swap_and_confirm(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", allergens=["peanuts"], city="Bengaluru", budget=1500)

    # Turn 1: initial request -> recommends & previews, NEVER auto-places
    r1 = client.post(
        "/api/agent/chat",
        headers=h,
        json={"message": "order something spicy under 350 that arrives in 30 minutes, no peanuts, I am vegetarian"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    sid = d1["session_id"]
    assert d1["active_order"] is None
    assert d1["requires_confirmation"] is True
    assert len(d1["tool_trace"]) >= 2

    # Turn 2: "make it two" -> updates quantity in context
    r2 = client.post("/api/agent/chat", headers=h, json={"message": "make it two", "session_id": sid})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["cart"]["item_count"] == 2
    assert d2["active_order"] is None

    # Turn 3: "swap for something less spicy"
    r3 = client.post("/api/agent/chat", headers=h, json={"message": "swap for something less spicy", "session_id": sid})
    assert r3.status_code == 200
    assert r3.json()["active_order"] is None

    # Turn 4: explicit confirm -> places order
    r4 = client.post("/api/agent/chat", headers=h, json={"message": "Yes, confirm order", "session_id": sid})
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["active_order"] is not None
    assert d4["active_order"]["status"] == "PLACED"


def test_genie_clarifying_questions_and_allergen_refusal(client, make_eval_headers):
    h_veg, _ = make_eval_headers(diet="veg", city="Delhi")
    amb = client.post("/api/agent/chat", headers=h_veg, json={"message": "something nice"}).json()
    assert amb["needs_clarification"] is True
    assert amb["active_order"] is None

    m2 = client.post("/api/agent/chat", headers=h_veg, json={"message": "make it two"}).json()
    assert m2["needs_clarification"] is True

    h_shell, _ = make_eval_headers(diet="nonveg", allergens=["shellfish"], city="Chennai")
    trap = client.post("/api/agent/chat", headers=h_shell, json={"message": "I want prawn curry"}).json()
    assert trap["active_order"] is None
    assert "shellfish" in trap["reply"].lower()


def test_genie_sse_stream_endpoint(client, make_eval_headers):
    h, _ = make_eval_headers(diet="jain", city="Mumbai")
    with client.stream("POST", "/api/agent/chat/stream", headers=h, json={"message": "get me a light jain lunch"}) as r:
        assert r.status_code == 200
        body = "".join(r.iter_text())
    assert "event: tool_call" in body
    assert "event: tool_result" in body
    assert "event: token" in body
    assert "event: done" in body
