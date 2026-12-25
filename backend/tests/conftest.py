"""Pytest fixtures for Twiggy Genie backend test suite."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use isolated test SQLite DB so tests never mutate dev data
TEST_DB = BACKEND_DIR / "test_twiggy_genie.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-pytest-only-do-not-use-in-prod"
os.environ["LLM_PROVIDER"] = "local"
os.environ["ORDER_SIMULATOR_STEP_SECONDS"] = "60"
os.environ["RATE_LIMIT_AUTH_PER_MINUTE"] = "300"
os.environ["RATE_LIMIT_AGENT_PER_MINUTE"] = "300"
os.environ["RATE_LIMIT_ORDERS_PER_MINUTE"] = "300"

from app.config import get_settings

get_settings.cache_clear()

from app.database import Base, SessionLocal, engine, init_db
from app.main import app
from app.services.seed import seed_database


@pytest.fixture(scope="session", autouse=True)
def _setup_test_db():
    Base.metadata.drop_all(bind=engine)
    init_db(engine)
    with SessionLocal() as db:
        seed_database(db)
    yield
    engine.dispose()
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_eval_headers(client):
    def _make(diet="veg", allergens=None, city="Bengaluru", budget=None):
        payload = {"diet": diet, "allergens": allergens or [], "city": city}
        if budget is not None:
            payload["budget"] = budget
        r = client.post("/api/eval/token", json=payload)
        assert r.status_code == 200, r.text
        token = r.json()["token"]
        return {"Authorization": f"Bearer {token}"}, token

    return _make
