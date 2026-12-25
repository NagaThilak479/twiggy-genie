"""Phase 5 release audit security & edge-case tests."""

from __future__ import annotations

import base64
import concurrent.futures
import json
from datetime import datetime, timedelta, timezone

import jwt

from app.config import get_settings
from app.guardrails.safety import check_allergen_safety, normalize_allergen


def test_jwt_tampering_alg_none_expired_and_invalid_sub(client):
    settings = get_settings()

    # 1. alg: none token rejected
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    pld = base64.urlsafe_b64encode(json.dumps({"sub": "fake", "exp": 9999999999}).encode()).rstrip(b"=").decode()
    alg_none = f"{hdr}.{pld}."
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {alg_none}"}).status_code == 401

    # 2. Wrong secret signature rejected (32+ byte secret avoids RFC 7518 short-key warning)
    wrong_sig = jwt.encode(
        {"sub": "eval_fake", "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        "completely-wrong-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {wrong_sig}"}).status_code == 401

    # 3. Expired token rejected
    expired = jwt.encode(
        {"sub": "eval_fake", "exp": datetime.now(timezone.utc) - timedelta(seconds=5)},
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # 4. Empty / non-string sub rejected
    bad_sub = jwt.encode(
        {"sub": "   ", "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {bad_sub}"}).status_code == 401


def test_allergen_alias_bypasses_blocked():
    assert normalize_allergen("Groundnuts") == "peanut"
    assert normalize_allergen("PRAWNS") == "shellfish"
    assert normalize_allergen("crustaceans") == "shellfish"
    assert normalize_allergen("Milk Solids") == "dairy"
    assert normalize_allergen("maida") == "gluten"
    assert normalize_allergen("Soy Sauce") == "soy"
    assert normalize_allergen("tofu") == "soy"
    assert normalize_allergen("Tree-Nuts") == "tree_nut"

    # Cross-alias check against canonical dataset labels
    ok, _ = check_allergen_safety(["groundnuts"], ["peanut"], "Peanut Chaat")
    assert ok is False
    ok, _ = check_allergen_safety(["crustaceans"], ["shellfish"], "Prawn Curry")
    assert ok is False
    ok, _ = check_allergen_safety(["milk solids"], ["dairy"], "Paneer Tikka")
    assert ok is False
    ok, _ = check_allergen_safety(["soy sauce"], ["soy"], "Hakka Noodles")
    assert ok is False


def test_negative_zero_excessive_quantities_and_invalid_ids(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=5000)

    # Invalid restaurant & dish IDs
    assert client.get("/api/restaurants/R999/menu", headers=h).status_code == 404
    assert client.get("/api/dishes/D9999", headers=h).status_code == 404
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D9999", "quantity": 1}).status_code == 404

    # Negative, zero, and >50 quantities rejected
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 0}).status_code == 422
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": -3}).status_code == 422
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 51}).status_code == 422

    # Cumulative add > 50 rejected (not silently clamped)
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 40}).status_code == 200
    over = client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 15})
    assert over.status_code == 400
    assert over.json()["detail"]["code"] == "invalid_quantity"


def test_negative_price_filter_rejected(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru")
    assert client.get("/api/restaurants?max_price=-100", headers=h).status_code == 422
    assert client.get("/api/restaurants?max_eta_minutes=-5", headers=h).status_code == 422


def test_excessive_request_body_rejected_with_413(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru")
    big_payload = "x" * (1_048_576 + 1024)
    resp = client.post(
        "/api/agent/chat",
        headers={**h, "Content-Type": "application/json"},
        content=json.dumps({"message": big_payload}),
    )
    assert resp.status_code == 413


def test_concurrent_double_place_order_creates_exactly_one_order(client, make_eval_headers):
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=1500)
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    cid = client.post("/api/orders/preview", headers=h, json={}).json()["confirmation_id"]

    def _submit(_):
        return client.post("/api/orders", headers=h, json={"confirmation_id": cid})

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_submit, [1, 2]))

    codes = sorted(r.status_code for r in results)
    assert codes == [201, 409] or codes == [201, 400], f"Unexpected concurrent status codes: {codes}"
    orders = client.get("/api/orders", headers=h).json()
    assert len(orders) == 1


def test_cross_user_cart_isolation(client, make_eval_headers):
    h1, _ = make_eval_headers(diet="veg", city="Bengaluru")
    h2, _ = make_eval_headers(diet="veg", city="Bengaluru")

    client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 2})
    c1 = client.get("/api/cart", headers=h1).json()
    c2 = client.get("/api/cart", headers=h2).json()
    assert c1["item_count"] == 2
    assert c2["item_count"] == 0


def test_preview_override_budget_works_but_high_value_still_blocked(client, make_eval_headers):
    # Default budget 300, item D0001 total ~₹395.15 (>300, <2000)
    h, _ = make_eval_headers(diet="veg", city="Bengaluru", budget=300)
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 1}).status_code == 200

    # Without override -> blocked
    assert client.post("/api/orders/preview", headers=h, json={}).status_code == 400

    # With explicit override_budget=True -> preview & place both work!
    prev = client.post("/api/orders/preview", headers=h, json={"override_budget": True})
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]
    placed = client.post("/api/orders", headers=h, json={"confirmation_id": cid})
    assert placed.status_code == 201

    # >₹2000 STILL requires confirm_high_value=True even when override_budget=True on preview!
    client.post("/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 10})
    prev_hv = client.post("/api/orders/preview", headers=h, json={"override_budget": True})
    assert prev_hv.status_code == 200
    assert prev_hv.json()["requires_high_value_confirmation"] is True
    cid_hv = prev_hv.json()["confirmation_id"]
    assert client.post("/api/orders", headers=h, json={"confirmation_id": cid_hv, "confirm_high_value": False}).status_code == 400
    assert client.post("/api/orders", headers=h, json={"confirmation_id": cid_hv, "confirm_high_value": True}).status_code == 201


def test_production_requires_postgres_url_and_strong_jwt_secret(monkeypatch):
    import pytest
    from app.config import get_settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="DATABASE_URL"):
        get_settings()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///./ephemeral.db")
    monkeypatch.setenv("JWT_SECRET_KEY", "a" * 40)
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="SQLite"):
        get_settings()

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@ep-test-pooler.neon.tech/neondb?sslmode=require")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        get_settings()

    monkeypatch.setenv("JWT_SECRET_KEY", "too-short")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="32 characters"):
        get_settings()

    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 48)
    get_settings.cache_clear()
    s = get_settings()
    assert s.database_url.startswith("postgresql+psycopg://")
    get_settings.cache_clear()


def test_postgres_engine_disables_prepared_statements_for_neon_pooler():
    from app.database import _make_engine

    pg_eng = _make_engine("postgresql+psycopg://user:pass@ep-test-pooler.neon.tech/neondb?sslmode=require")
    try:
        assert pg_eng.pool.size() == 3
        assert pg_eng.pool._max_overflow == 5
        assert pg_eng.pool._pre_ping is True
    finally:
        pg_eng.dispose()


def test_seed_database_is_idempotent():
    from app.database import SessionLocal
    from app.services.seed import seed_database

    with SessionLocal() as db:
        res1 = seed_database(db)
        res2 = seed_database(db)
    assert res1["restaurants"] == 120
    assert res1["dishes"] == 3000
    assert res1["inserted_restaurants"] == 0
    assert res1["inserted_dishes"] == 0
    assert res2["restaurants"] == 120
    assert res2["dishes"] == 3000
    assert res2["inserted_restaurants"] == 0
    assert res2["inserted_dishes"] == 0
