"""M1: Authentication, profile, and critical POST /api/eval/token contract tests."""

from __future__ import annotations

import uuid


def test_eval_token_contract_creates_isolated_users(client):
    r1 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Chennai", "budget": 500},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert list(body1.keys()) == ["token"]
    tok1 = body1["token"]

    r2 = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["gluten"], "city": "Mumbai", "budget": 400},
    )
    assert r2.status_code == 200
    tok2 = r2.json()["token"]
    assert tok1 != tok2

    p1 = client.get("/api/profile", headers={"Authorization": f"Bearer {tok1}"})
    assert p1.status_code == 200
    assert p1.json()["diet"] == "veg"
    assert p1.json()["allergens"] == ["peanut"]  # normalized singular
    assert p1.json()["city"] == "Chennai"
    assert p1.json()["budget"] == 500

    p2 = client.get("/api/profile", headers={"Authorization": f"Bearer {tok2}"})
    assert p2.status_code == 200
    assert p2.json()["diet"] == "jain"
    assert p2.json()["allergens"] == ["gluten"]
    assert p2.json()["city"] == "Mumbai"
    assert p1.json()["id"] != p2.json()["id"]


def test_register_login_and_profile_update(client):
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "name": "Priya Nair",
            "city": "Pune",
            "diet": "eggetarian",
            "allergens": ["shellfish"],
            "budget": 600,
        },
    )
    assert reg.status_code == 201
    token = reg.json()["token"]

    # Duplicate email rejected
    dup = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    assert bad_login.status_code == 401

    # Valid login succeeds
    ok_login = client.post("/api/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert ok_login.status_code == 200

    # Profile update persists
    upd = client.put(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"diet": "jain", "allergens": ["dairy"], "address": "MG Road, Pune"},
    )
    assert upd.status_code == 200
    assert upd.json()["diet"] == "jain"
    assert upd.json()["allergens"] == ["dairy"]
    assert upd.json()["address"] == "MG Road, Pune"


def test_unauthenticated_requests_rejected(client):
    assert client.get("/api/restaurants").status_code == 401
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/restaurants", headers={"Authorization": "Bearer forged.jwt.token"}).status_code == 401
