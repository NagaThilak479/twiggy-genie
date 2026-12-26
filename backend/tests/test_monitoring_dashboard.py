"""Tests for Live Testing & Observability Dashboard API, auth, redaction, and event isolation."""

from __future__ import annotations

import time

from app.observability.events import emit_event, redact_sensitive


def test_secret_redaction_strips_keys_tokens_and_confirmations():
    raw = {
        "api_key": "AIzaSySUPER_SECRET_1234567890",
        "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.abcdefg12345.sig",
        "password": "my-secret-password",
        "nested": {
            "x-goog-api-key": "topsecret",
            "note": "Do not leak AIzaSyABCDEF1234567890123 or sk-1234567890abcdefghij or cfm_abcdefghijklmnopqrstuv",
        },
    }
    clean = redact_sensitive(raw)
    assert clean["api_key"] == "[REDACTED]"
    assert clean["authorization"] == "[REDACTED]"
    assert clean["password"] == "[REDACTED]"
    assert clean["nested"]["x-goog-api-key"] == "[REDACTED]"
    assert "AIzaSy" not in clean["nested"]["note"]
    assert "sk-123456" not in clean["nested"]["note"]
    assert "cfm_abcdef" not in clean["nested"]["note"]


def test_monitoring_endpoints_require_auth(client):
    assert client.get("/api/monitoring/config").status_code == 401
    assert client.get("/api/monitoring/runs").status_code == 401
    assert client.get("/api/monitoring/live/events").status_code == 401
    assert client.post("/api/monitoring/runs/start", json={"mode": "single", "provider": "local", "intent_id": 1}).status_code == 401


def test_monitoring_config_exposes_no_secrets(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru")
    r = client.get("/api/monitoring/config", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert len(body["intents"]) == 40
    assert len(body["providers"]) == 4
    body_str = str(body)
    assert "AIza" not in body_str
    assert "sk-" not in body_str


def test_single_run_emits_real_events_and_enforces_cross_user_isolation(client, make_eval_headers):
    from app.database import SessionLocal
    from app.models.entities import User

    h1, _ = make_eval_headers(diet="veg", city="Chennai", budget=500)
    h2, _ = make_eval_headers(diet="veg", city="Mumbai", budget=500)

    # Finding #4: Normal customer CANNOT start evaluation runs
    denied = client.post(
        "/api/monitoring/runs/start",
        headers=h1,
        json={"mode": "single", "provider": "local", "intent_id": 1},
    )
    assert denied.status_code == 403

    # Promote User 1 directly in DB (seeded developer) to start the eval run
    u1_id = client.get("/api/auth/me", headers=h1).json()["id"]
    with SessionLocal() as db:
        row = db.get(User, u1_id)
        row.role = "developer"
        db.commit()

    # Start a real single read-only discovery run owned by User 1
    start = client.post(
        "/api/monitoring/runs/start",
        headers=h1,
        json={
            "mode": "single",
            "provider": "local",
            "custom_prompt": "Find vegetarian restaurants in Chennai that offer affordable meals.",
        },
    )
    assert start.status_code == 201, start.text
    run_id = start.json()["id"]

    # Wait briefly for single local run to complete
    deadline = time.time() + 10.0
    run_data = None
    while time.time() < deadline:
        rr = client.get(f"/api/monitoring/runs/{run_id}", headers=h1)
        assert rr.status_code == 200
        run_data = rr.json()
        if run_data["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            break
        time.sleep(0.15)

    assert run_data is not None and run_data["status"] == "COMPLETED"
    assert run_data["completed_tests"] == 1
    metrics = run_data["summary"]["metrics"]
    assert metrics["passed"] == 1
    assert metrics["safety_violations"] == 0

    # Real persisted events exist and include MCP tool completion without add_to_cart
    ev_resp = client.get(f"/api/monitoring/runs/{run_id}/events?after_id=0", headers=h1)
    assert ev_resp.status_code == 200
    events = ev_resp.json()
    assert len(events) > 0
    ev_types = {e["event_type"] for e in events}
    assert "run_started" in ev_types
    assert "mcp_tool_completed" in ev_types
    assert "run_completed" in ev_types
    tool_names = [e["payload"]["tool"] for e in events if e["event_type"] == "mcp_tool_completed"]
    assert "search_restaurants" in tool_names
    assert "add_to_cart" not in tool_names

    # Reconnect deduplication via after_id returns strictly newer events (none here)
    last_id = events[-1]["id"]
    ev_after = client.get(f"/api/monitoring/runs/{run_id}/events?after_id={last_id}", headers=h1).json()
    assert ev_after == []

    # User 2 CANNOT access User 1's run, events, stream, or cancel
    assert client.get(f"/api/monitoring/runs/{run_id}", headers=h2).status_code == 403
    assert client.get(f"/api/monitoring/runs/{run_id}/events", headers=h2).status_code == 403
    assert client.get(f"/api/monitoring/runs/{run_id}/stream", headers=h2).status_code == 403
    assert client.post(f"/api/monitoring/runs/{run_id}/cancel", headers=h2).status_code == 403


def test_live_chat_emits_user_scoped_monitoring_events(client, make_eval_headers):
    h1, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    h2, _ = make_eval_headers(diet="veg", city="Delhi", budget=500)

    r = client.post("/api/agent/chat", headers=h1, json={"message": "Show me the menu from R001"})
    assert r.status_code == 200

    ev1 = client.get("/api/monitoring/live/events", headers=h1).json()
    ev2 = client.get("/api/monitoring/live/events", headers=h2).json()
    assert any(e["event_type"] == "mcp_tool_completed" and e["payload"]["tool"] == "get_menu" for e in ev1)
    assert ev2 == []  # strict user isolation
