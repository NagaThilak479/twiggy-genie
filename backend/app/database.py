"""SQLAlchemy database engine and session management (PostgreSQL & SQLite portable)."""

from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _make_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

        return engine

    connect_args: dict = {}
    if database_url.startswith("postgresql+psycopg"):
        # Disable psycopg3 server-side prepared statements for Neon pooled (PgBouncer) compatibility
        # while remaining fully compatible with direct PostgreSQL connections.
        connect_args["prepare_threshold"] = None

    return create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
        future=True,
    )


settings = get_settings()
engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_schema_columns(target_engine: Engine) -> None:
    """Idempotently add newly introduced nullable/defaulted columns on existing DBs."""
    migrations = [
        ("users", "role", "VARCHAR(32) NOT NULL DEFAULT 'customer'"),
        ("orders", "delivery_partner_id", "VARCHAR(64)"),
        ("orders", "delivery_partner_name", "VARCHAR(120)"),
    ]
    insp = inspect(target_engine)
    tables = set(insp.get_table_names())
    with target_engine.begin() as conn:
        for table, col, ddl in migrations:
            if table not in tables:
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            if col not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def init_db(target_engine: Engine | None = None) -> None:
    """Create all tables if they do not exist and apply safe additive column upgrades."""
    from app.models import entities  # noqa: F401

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    _ensure_schema_columns(eng)
