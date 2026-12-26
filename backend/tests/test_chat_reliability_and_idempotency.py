"""Regression tests for chat stream deadline and client_request_id idempotency on retries."""

from __future__ import annotations

import threading
import time

from app.routers import agent as agent_router
from app.schemas.agent import ChatResponse


def _fake_response(session_id: str = "chat_test", reply: str = "Cached reply") -> ChatResponse:
    return ChatResponse(
        session_id=session_id,
        reply=reply,
        provider="local_rule_engine",
        tool_trace=[],
        recommended_restaurants=[],
        recommended_dishes=[],
    )


def test_chat_retry_with_same_client_request_id_runs_once(client, make_eval_headers, monkeypatch):
    agent_router._reset_idempotency_cache()
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    calls = {"count": 0}

    def _fake_turn(**kwargs):
        calls["count"] += 1
        return _fake_response(reply=f"Run #{calls['count']}")

    monkeypatch.setattr(agent_router, "run_genie_turn", _fake_turn)

    r1 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "Add 1 masala dosa", "client_request_id": "req-abc-123"},
    )
    assert r1.status_code == 200
    assert r1.json()["reply"] == "Run #1"

    # Retrying with same client_request_id returns cached reply without re-running
    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "Add 1 masala dosa", "client_request_id": "req-abc-123"},
    )
    assert r2.status_code == 200
    assert r2.json()["reply"] == "Run #1"
    assert calls["count"] == 1


def test_chat_stream_retry_with_same_client_request_id_runs_once(client, make_eval_headers, monkeypatch):
    agent_router._reset_idempotency_cache()
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    calls = {"count": 0}

    def _fake_turn(**kwargs):
        calls["count"] += 1
        resp = _fake_response(reply=f"Stream #{calls['count']}")
        if kwargs.get("on_event"):
            kwargs["on_event"]("done", resp.model_dump(mode="json"))
        return resp

    monkeypatch.setattr(agent_router, "run_genie_turn", _fake_turn)

    with client.stream(
        "POST",
        "/api/agent/chat/stream",
        headers=headers,
        json={"message": "Order dosa", "client_request_id": "stream-xyz-1"},
    ) as r1:
        body1 = "".join(r1.iter_text())
    assert "event: done" in body1
    assert "Stream #1" in body1

    with client.stream(
        "POST",
        "/api/agent/chat/stream",
        headers=headers,
        json={"message": "Order dosa", "client_request_id": "stream-xyz-1"},
    ) as r2:
        body2 = "".join(r2.iter_text())
    assert "event: done" in body2
    assert "Stream #1" in body2
    assert calls["count"] == 1


def test_chat_stream_rejects_duplicate_while_still_running(client, make_eval_headers, monkeypatch):
    agent_router._reset_idempotency_cache()
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    started = threading.Event()
    release = threading.Event()

    def _slow_turn(**kwargs):
        started.set()
        release.wait(timeout=5.0)
        resp = _fake_response(reply="Finished once")
        if kwargs.get("on_event"):
            kwargs["on_event"]("done", resp.model_dump(mode="json"))
        return resp

    monkeypatch.setattr(agent_router, "run_genie_turn", _slow_turn)

    def _first():
        with client.stream(
            "POST",
            "/api/agent/chat/stream",
            headers=headers,
            json={"message": "Add dosa", "client_request_id": "in-flight-1"},
        ) as r:
            return "".join(r.iter_text())

    t = threading.Thread(target=_first)
    t.start()
    assert started.wait(timeout=3.0)

    r_dup = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "Add dosa", "client_request_id": "in-flight-1"},
    )
    assert r_dup.status_code == 409

    release.set()
    t.join(timeout=5.0)


def test_chat_stream_emits_error_on_deadline_instead_of_hanging(client, make_eval_headers, monkeypatch):
    agent_router._reset_idempotency_cache()
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=500)
    release = threading.Event()
    monkeypatch.setattr(agent_router, "CHAT_STREAM_DEADLINE_SECONDS", 0.3)

    def _hanging_turn(**kwargs):
        release.wait(timeout=3.0)
        return _fake_response(reply="Too late")

    monkeypatch.setattr(agent_router, "run_genie_turn", _hanging_turn)

    t0 = time.monotonic()
    try:
        with client.stream(
            "POST",
            "/api/agent/chat/stream",
            headers=headers,
            json={"message": "Recommend lunch", "client_request_id": "hang-1"},
        ) as r:
            assert r.status_code == 200
            body = "".join(r.iter_text())
    finally:
        release.set()

    elapsed = time.monotonic() - t0
    assert elapsed < 2.5
    assert "event: error" in body
    assert "timed out" in body.lower()
