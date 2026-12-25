"""Application configuration loaded from environment variables."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"

# Representative city-center coordinates used when a user profile has no lat/lng
CITY_DEFAULT_COORDS: Dict[str, Tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Twiggy Genie"
    app_version: str = "1.0.0"
    environment: str = "development"

    # Database: PostgreSQL in production, SQLite fallback for local dev/tests
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'twiggy_genie.db').as_posix()}"

    # JWT
    jwt_secret_key: str = secrets.token_urlsafe(32)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # Confirmation & guardrails
    confirmation_ttl_seconds: int = 600
    high_value_order_threshold: float = 2000.0
    delivery_fee_flat: float = 35.0
    delivery_free_above: float = 500.0
    tax_rate: float = 0.05  # 5% GST

    # Order lifecycle simulator
    order_simulator_step_seconds: int = 20

    # Security / request limits
    max_request_body_bytes: int = 1_048_576  # 1 MB
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 60
    rate_limit_agent_per_minute: int = 30
    rate_limit_orders_per_minute: int = 40
    # Comma-separated emails automatically granted developer role (for /#dev/mcp & /#dev/live)
    developer_emails: str = ""
    # Optional API key for authenticated external delivery-partner GPS devices
    delivery_partner_api_key: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Dataset
    dataset_dir: str = str(DEFAULT_DATASET_DIR)
    auto_seed: bool = True

    # LLM provider abstraction (never hardcode API keys)
    llm_provider: str = "auto"  # auto | openai | anthropic | gemini | local
    llm_model: str = ""
    llm_fallback_models: str = "gemini-flash-lite-latest,gemini-3.5-flash-lite"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    @field_validator(
        "gemini_api_key",
        "openai_api_key",
        "anthropic_api_key",
        "llm_provider",
        "llm_model",
        "llm_fallback_models",
        mode="before",
    )
    @classmethod
    def strip_llm_env_vars(cls, v):
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_db_url(cls, v: str) -> str:
        # Render / Heroku often provide postgres:// URLs
        if isinstance(v, str) and v.startswith("postgres://"):
            return v.replace("postgres://", "postgresql+psycopg://", 1)
        if isinstance(v, str) and v.startswith("postgresql://"):
            return v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["*"]

    @property
    def developer_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.developer_emails.split(",") if e.strip()}

    @property
    def llm_fallback_model_list(self) -> List[str]:
        seen: set[str] = set()
        out: List[str] = []
        for raw in (self.llm_fallback_models or "").split(","):
            m = raw.strip()
            if m and m not in seen:
                seen.add(m)
                out.append(m)
        return out

    @property
    def dataset_path(self) -> Path:
        p = Path(self.dataset_dir)
        if not p.is_absolute():
            return (BACKEND_DIR / p).resolve()
        return p

    def active_llm_provider(self) -> str:
        choice = (self.llm_provider or "auto").lower().strip()
        if choice == "auto":
            if self.openai_api_key:
                return "openai"
            if self.anthropic_api_key:
                return "anthropic"
            if self.gemini_api_key:
                return "gemini"
            return "local"
        if choice == "openai" and self.openai_api_key:
            return "openai"
        if choice == "anthropic" and self.anthropic_api_key:
            return "anthropic"
        if choice == "gemini" and self.gemini_api_key:
            return "gemini"
        return "local"


@lru_cache
def get_settings() -> Settings:
    import os

    s = Settings()
    is_prod = s.environment.lower().strip() in {"production", "prod"}
    if is_prod:
        raw_db_url = os.getenv("DATABASE_URL", "").strip()
        if not raw_db_url:
            raise ValueError(
                "DATABASE_URL must be explicitly set when ENVIRONMENT=production "
                "(ephemeral SQLite fallback is disabled in production)."
            )
        if s.database_url.lower().startswith("sqlite"):
            raise ValueError(
                "SQLite is not allowed when ENVIRONMENT=production. "
                "Provide a PostgreSQL DATABASE_URL (e.g., Neon PostgreSQL)."
            )

        raw_jwt = os.getenv("JWT_SECRET_KEY", "").strip()
        if not raw_jwt:
            raise ValueError(
                "JWT_SECRET_KEY must be explicitly set when ENVIRONMENT=production "
                "(random ephemeral secrets are disabled in production)."
            )
        if len(raw_jwt) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters long in production."
            )
    return s
