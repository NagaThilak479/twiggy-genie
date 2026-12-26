"""Tests for live delivery tracking, GPS authorization, partner assignment, demo mode labeling, SSE replay, and developer roles."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

from app.config import get_settings
from app.database import SessionLocal
from app.models.entities import User
from app.routers import tracking as tracking_router


def _place_test_order(client, headers) -> str:
    r = client.get("/api/restaurants", params={"city": "Bengaluru", "open_only": True, "limit": 5}, headers=headers)
    assert r.status_code == 200, r.text
    rests = r.json()["restaurants"]
    assert len(rests) > 0

    chosen_dish = None
    for rest in rests:
        mr = client.get(
            f"/api/restaurants/{rest['id']}/menu",
            params={"only_eligible": True},
            headers=headers,
        )
        assert mr.status_code == 200
        dishes = mr.json()["dishes"]
        if dishes:
            chosen_dish = dishes[0]
            break
    assert chosen_dish is not None

    ar = client.post(
        "/api/cart/items",
        json={"dish_id": chosen_dish["id"], "quantity": 1},
        headers=headers,
    )
    assert ar.status_code == 200, ar.text

    pr = client.post("/api/orders/preview", json={"override_budget": True}, headers=headers)
    assert pr.status_code == 200, pr.text
    conf_id = pr.json()["confirmation_id"]

    or_res = client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "confirm_high_value": True},
        headers=headers,
    )
    assert or_res.status_code == 201, or_res.text
    return or_res.json()["id"]


def test_tracking_auth_and_cross_user_isolation(client, make_eval_headers):
    headers_a, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    headers_b, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    order_id = _place_test_order(client, headers_a)

    # Unauthenticated access rejected
    assert client.get(f"/api/orders/{order_id}/tracking").status_code == 401
    assert client.post(f"/api/orders/{order_id}/tracking/demo", json={"action": "step"}).status_code == 401
    assert client.get(f"/api/orders/{order_id}/tracking/stream").status_code == 401

    # Owner gets snapshot with 7 customer-facing stages
    snap_res = client.get(f"/api/orders/{order_id}/tracking", headers=headers_a)
    assert snap_res.status_code == 200, snap_res.text
    snap = snap_res.json()
    assert snap["order_id"] == order_id
    assert len(snap["stages"]) == 7
    assert snap["source_mode"] == "AWAITING_LOCATION"
    assert snap["is_simulated"] is False
    assert isinstance(snap["destination_is_estimated"], bool)
    assert len(snap["route"]) >= 5

    # Cross-user access strictly blocked (403)
    assert client.get(f"/api/orders/{order_id}/tracking", headers=headers_b).status_code == 403
    assert client.post(f"/api/orders/{order_id}/tracking/demo", json={"action": "step"}, headers=headers_b).status_code == 403
    assert client.get(f"/api/orders/{order_id}/tracking/stream", headers=headers_b).status_code == 403


def test_gps_assignment_identity_timestamp_and_coordinate_validation(client, make_eval_headers, monkeypatch):
    headers_a, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    order_id = _place_test_order(client, headers_a)

    monkeypatch.setenv("DELIVERY_PARTNER_API_KEY", "test-partner-key-123")
    get_settings.cache_clear()
    try:
        # Register two courier accounts
        c1 = client.post(
            "/api/auth/register",
            json={
                "email": "courier-one@example.com",
                "password": "StrongPassword123!",
                "name": "Courier One",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": [],
            },
        )
        c2 = client.post(
            "/api/auth/register",
            json={
                "email": "courier-two@example.com",
                "password": "StrongPassword123!",
                "name": "Courier Two",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": [],
            },
        )
        assert c1.status_code == 201 and c2.status_code == 201
        c1_id, c1_token = c1.json()["user"]["id"], c1.json()["token"]
        c2_id, c2_token = c2.json()["user"]["id"], c2.json()["token"]
        with SessionLocal() as db:
            db.get(User, c1_id).role = "courier"
            db.get(User, c2_id).role = "courier"
            db.commit()

        base_body = {
            "delivery_partner_id": c1_id,
            "delivery_partner_name": "Courier One",
            "latitude": 12.9725,
            "longitude": 77.5960,
        }

        # Unauthenticated / wrong key / normal customer rejected
        assert client.post(f"/api/orders/{order_id}/location", json=base_body).status_code == 401
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json=base_body,
                headers={"X-Delivery-Api-Key": "wrong-key"},
            ).status_code
            == 401
        )
        assert (
            client.post(f"/api/orders/{order_id}/location", json=base_body, headers=headers_a).status_code == 403
        )

        # Unassigned courier cannot update before assignment
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json=base_body,
                headers={"Authorization": f"Bearer {c1_token}"},
            ).status_code
            == 403
        )

        # Customer cannot assign a partner
        assert (
            client.post(
                f"/api/orders/{order_id}/assign-partner",
                json={"delivery_partner_id": c1_id, "delivery_partner_name": "Courier One"},
                headers=headers_a,
            ).status_code
            == 403
        )

        # Dispatch API key assigns Courier One
        assign = client.post(
            f"/api/orders/{order_id}/assign-partner",
            json={"delivery_partner_id": c1_id, "delivery_partner_name": "Courier One"},
            headers={"X-Delivery-Api-Key": "test-partner-key-123"},
        )
        assert assign.status_code == 200, assign.text

        # Out-of-bounds coordinates -> 422
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "latitude": 120.0},
                headers={"Authorization": f"Bearer {c1_token}"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "longitude": -200.0},
                headers={"Authorization": f"Bearer {c1_token}"},
            ).status_code
            == 422
        )

        # Stale / future timestamps rejected -> 422
        future_ts = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        stale_ts = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "timestamp": future_ts},
                headers={"Authorization": f"Bearer {c1_token}"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "timestamp": stale_ts},
                headers={"Authorization": f"Bearer {c1_token}"},
            ).status_code
            == 422
        )

        # Courier Two cannot update Courier One's order (even if impersonating ID)
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "delivery_partner_id": c2_id},
                headers={"Authorization": f"Bearer {c2_token}"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "delivery_partner_id": c1_id},
                headers={"Authorization": f"Bearer {c2_token}"},
            ).status_code
            == 403
        )

        # API key with mismatched partner ID also rejected -> 403
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "delivery_partner_id": c2_id},
                headers={"X-Delivery-Api-Key": "test-partner-key-123"},
            ).status_code
            == 403
        )

        # Assigned Courier One succeeds and persists strictly LIVE_GPS
        ok_res = client.post(
            f"/api/orders/{order_id}/location",
            json={**base_body, "latitude": 12.9740, "longitude": 77.5980},
            headers={"Authorization": f"Bearer {c1_token}"},
        )
        assert ok_res.status_code == 200, ok_res.text
        assert ok_res.json()["location"]["source"] == "LIVE_GPS"
        assert ok_res.json()["location"]["partner_id"] == c1_id

        snap = client.get(f"/api/orders/{order_id}/tracking", headers=headers_a).json()
        assert snap["source_mode"] == "LIVE_GPS"
        assert snap["is_simulated"] is False

        # Cancelled order rejects GPS updates (409)
        cancel_res = client.post(f"/api/orders/{order_id}/cancel", json={"reason": "test"}, headers=headers_a)
        assert cancel_res.status_code == 200
        assert (
            client.post(
                f"/api/orders/{order_id}/location",
                json={**base_body, "latitude": 12.9750, "longitude": 77.5990},
                headers={"Authorization": f"Bearer {c1_token}"},
            ).status_code
            == 409
        )
    finally:
        monkeypatch.delenv("DELIVERY_PARTNER_API_KEY", raising=False)
        get_settings.cache_clear()


def test_demo_simulation_visits_all_seven_stages_and_stops_at_delivered(client, make_eval_headers):
    headers_a, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    order_id = _place_test_order(client, headers_a)

    seen_stages = []
    etas = []
    distances = []
    last_snap = None
    for _ in range(13):
        sr = client.post(f"/api/orders/{order_id}/tracking/demo", json={"action": "step"}, headers=headers_a)
        assert sr.status_code == 200, sr.text
        loc = sr.json()["location"]
        assert loc["source"] == "DEMO_SIMULATION"
        seen_stages.append(loc["tracking_stage_index"])
        etas.append(loc["eta_minutes"])
        distances.append(loc["remaining_distance_km"])
        last_snap = sr.json()["snapshot"]

    # Every single one of the 7 stages (0..6) must be visited in order
    assert sorted(set(seen_stages)) == [0, 1, 2, 3, 4, 5, 6], f"Stages seen: {seen_stages}"
    assert distances[-1] <= distances[0]
    assert etas[-1] == 0 and etas[0] > 0
    assert last_snap["order_status"] == "DELIVERED"
    assert last_snap["tracking_stage_index"] == 6
    assert last_snap["eta_minutes"] == 0
    assert last_snap["is_simulated"] is True

    # Further steps after DELIVERED are rejected cleanly (409)
    extra = client.post(f"/api/orders/{order_id}/tracking/demo", json={"action": "step"}, headers=headers_a)
    assert extra.status_code == 409


def test_sse_stream_reconnect_deduplicates_events(client, make_eval_headers):
    headers_a, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    order_id = _place_test_order(client, headers_a)

    ev1 = client.post(f"/api/orders/{order_id}/tracking/demo", json={"action": "step"}, headers=headers_a).json()["location"]
    ev2 = client.post(f"/api/orders/{order_id}/tracking/demo", json={"action": "step"}, headers=headers_a).json()["location"]
    assert ev2["id"] > ev1["id"]

    with SessionLocal() as db:
        owner_id = client.get("/api/profile", headers=headers_a).json()["id"]
        owner = db.get(User, owner_id)
        resp = tracking_router.stream_order_tracking(
            order_id=order_id,
            after_id=ev1["id"],
            last_event_id=None,
            current_user=owner,
            db=db,
        )

        async def _read_first_two_chunks():
            it = resp.body_iterator
            first = await it.__anext__()
            second = await it.__anext__()
            await it.aclose()
            return first, second

        c1, c2 = asyncio.run(_read_first_two_chunks())
        if isinstance(c1, bytes):
            c1 = c1.decode("utf-8")
        if isinstance(c2, bytes):
            c2 = c2.decode("utf-8")

        assert c1 == ": connected\n\n"
        assert f"id: {ev2['id']}" in c2
        data_line = [ln for ln in c2.splitlines() if ln.startswith("data:")][0]
        parsed = json.loads(data_line[5:].strip())
        assert parsed["id"] == ev2["id"]
        assert parsed["source"] == "DEMO_SIMULATION"


def test_developer_role_not_self_granted_via_env_allowlist(client, monkeypatch):
    """Finding #3: allowlisted email must NOT self-elevate to developer on register or login."""
    monkeypatch.setenv("DEVELOPER_EMAILS", "admin@example.com")
    get_settings.cache_clear()
    try:
        cust = client.post(
            "/api/auth/register",
            json={
                "email": "shopper@example.com",
                "password": "StrongPassword123!",
                "name": "Normal Shopper",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": [],
            },
        )
        assert cust.status_code == 201
        assert cust.json()["user"]["role"] == "customer"

        dev = client.post(
            "/api/auth/register",
            json={
                "email": "admin@example.com",
                "password": "StrongPassword123!",
                "name": "Attempted Dev",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": [],
            },
        )
        assert dev.status_code == 201
        assert dev.json()["user"]["role"] == "customer"

        # Logging in again still must NOT auto-promote without verified ownership
        login = client.post(
            "/api/auth/login",
            json={"email": "admin@example.com", "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        assert login.json()["user"]["role"] == "customer"

        # A DB-seeded developer account retains its role on login
        with SessionLocal() as db:
            u = db.get(User, dev.json()["user"]["id"])
            u.role = "developer"
            db.commit()
        seeded_login = client.post(
            "/api/auth/login",
            json={"email": "admin@example.com", "password": "StrongPassword123!"},
        )
        assert seeded_login.status_code == 200
        assert seeded_login.json()["user"]["role"] == "developer"
    finally:
        monkeypatch.delenv("DEVELOPER_EMAILS", raising=False)
        get_settings.cache_clear()
