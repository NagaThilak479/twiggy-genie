"""M2: Commerce API, dataset integrity, deterministic ETA, and lifecycle simulator tests."""

from __future__ import annotations

from app.services.eta import estimate_eta, haversine_km


def test_dataset_health_and_exact_ids(client, make_eval_headers):
    h = client.get("/health").json()
    assert h["restaurants"] == 120
    assert h["dishes"] == 3000

    headers, _ = make_eval_headers(diet="nonveg", city="Bengaluru")
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200
    data = menu.json()
    assert data["restaurant"]["id"] == "R001"
    assert data["dish_count"] == 25

    dish = client.get("/api/dishes/D0001", headers=headers)
    assert dish.status_code == 200
    assert dish.json()["id"] == "D0001"
    assert dish.json()["restaurant_id"] == "R001"


def test_restaurant_filters_and_deterministic_eta(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", city="Mumbai")
    res = client.get("/api/restaurants?max_price=350&min_rating=3.5&open_only=true", headers=headers)
    assert res.status_code == 200
    restaurants = res.json()["restaurants"]
    assert len(restaurants) > 0
    for r in restaurants:
        assert r["city"] == "Mumbai"
        assert r["is_open"] is True
        assert r["rating"] >= 3.5
        assert r["estimated_eta_minutes"] > 0

    # Deterministic ETA check
    eta1 = estimate_eta(12.9716, 77.5946, 13.04221, 77.61355, prep_minutes=10)
    eta2 = estimate_eta(12.9716, 77.5946, 13.04221, 77.61355, prep_minutes=10)
    assert eta1 == eta2
    assert eta1.eta_minutes == eta1.prep_minutes + eta1.travel_minutes
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0


def test_cart_order_lifecycle_and_cancel(client, make_eval_headers):
    headers, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1000)

    # Add D0001 (veg, R001, ₹343)
    add = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert add.status_code == 200
    assert add.json()["item_count"] == 1

    # Update quantity to 2
    upd = client.put("/api/cart/items/D0001", headers=headers, json={"quantity": 2})
    assert upd.status_code == 200
    assert upd.json()["item_count"] == 2

    # Preview & place
    prev = client.post("/api/orders/preview", headers=headers, json={})
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]

    order = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert order.status_code == 201
    oid = order.json()["id"]
    assert order.json()["status"] == "PLACED"

    # Cart cleared after placement
    cart_after = client.get("/api/cart", headers=headers)
    assert cart_after.json()["item_count"] == 0

    # Advance through lifecycle
    t1 = client.post(f"/api/orders/{oid}/advance", headers=headers)
    assert t1.status_code == 200
    assert t1.json()["status"] == "ACCEPTED"

    t2 = client.post(f"/api/orders/{oid}/advance", headers=headers)
    assert t2.json()["status"] == "PREPARING"

    # Cancel allowed in PREPARING
    cancel = client.post(f"/api/orders/{oid}/cancel", headers=headers, json={"reason": "Changed mind"})
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"

    # Cannot cancel twice
    cancel2 = client.post(f"/api/orders/{oid}/cancel", headers=headers)
    assert cancel2.status_code == 409
