"""Confirmation security & cross-user isolation tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.database import SessionLocal
from app.models.entities import OrderConfirmation


def test_forged_and_reused_confirmation_ids_rejected(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)

    # Forged confirmation ID
    r_forged = client.post("/api/orders", headers=headers, json={"confirmation_id": "cfm_forged_1234567890"})
    assert r_forged.status_code == 400
    assert r_forged.json()["detail"]["code"] == "invalid_confirmation_id"

    # Real preview & place once
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    cid = client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]
    ok = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert ok.status_code == 201

    # Reusing the same confirmation ID must fail even with an item back in cart
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    reused = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "reused_confirmation_id"


def test_expired_confirmation_id_rejected(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    cid = client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]

    # Expire it in DB
    with SessionLocal() as db:
        conf = db.get(OrderConfirmation, cid)
        conf.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=10)
        db.commit()

    resp = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "expired_confirmation_id"


def test_cart_modified_after_preview_rejected(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=2000)
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    cid = client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]

    # Modify cart after preview
    client.put("/api/cart/items/D0001", headers=headers, json={"quantity": 2})

    resp = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "cart_snapshot_mismatch"


def test_cross_user_confirmation_and_order_access_denied(client, make_eval_headers):
    h1, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)
    h2, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)

    client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1})
    cid1 = client.post("/api/orders/preview", headers=h1, json={}).json()["confirmation_id"]

    # User 2 cannot use User 1's confirmation ID
    client.post("/api/cart/items", headers=h2, json={"dish_id": "D0001", "quantity": 1})
    steal = client.post("/api/orders", headers=h2, json={"confirmation_id": cid1})
    assert steal.status_code == 403

    # User 1 places order; User 2 cannot view/track/cancel it
    oid = client.post("/api/orders", headers=h1, json={"confirmation_id": cid1}).json()["id"]
    assert client.get(f"/api/orders/{oid}", headers=h2).status_code == 403
    assert client.get(f"/api/orders/{oid}/track", headers=h2).status_code == 403
    assert client.post(f"/api/orders/{oid}/cancel", headers=h2).status_code == 403
