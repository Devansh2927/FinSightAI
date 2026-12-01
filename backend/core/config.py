"""Application settings, read from environment variables (and a local .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional at runtime
    pass

ROOT_DIR = Path(__file__).resolve().parents[2]
DEV_SECRET = "dev-only-secret-change-me-0123456789abcdef"


def normalize_database_url(url: str) -> str:
    """Accept the URL styles that Neon / Render / Heroku hand out."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    secret_key: str
    token_expire_minutes: int
    allowed_origins: list[str]
    model_path: Path
    admin_username: str
    admin_password: str | None
    analyst_password: str | None
    viewer_password: str | None

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    env = os.getenv("ENVIRONMENT", "development").lower()
    prod = env == "production"
    secret = os.getenv("SECRET_KEY", "")
    if prod and (not secret or secret == DEV_SECRET or len(secret) < 32):
        raise RuntimeError("SECRET_KEY must be set to a random value of 32+ characters in production")
    admin_pw = os.getenv("ADMIN_PASSWORD") or (None if prod else "admin123!")
    if prod and not admin_pw:
        raise RuntimeError("ADMIN_PASSWORD must be set in production")
    model_path = Path(os.getenv("MODEL_PATH", "models/fraud_model.joblib"))
    if not model_path.is_absolute():
        model_path = ROOT_DIR / model_path
    return Settings(
        environment=env,
        database_url=normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///finsight.db")),
        secret_key=secret or DEV_SECRET,
        token_expire_minutes=int(os.getenv("TOKEN_EXPIRE_MINUTES", "480")),
        allowed_origins=_split(os.getenv("ALLOWED_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501")),
        model_path=model_path,
        admin_username=os.getenv("ADMIN_USERNAME", "admin"),
        admin_password=admin_pw,
        analyst_password=os.getenv("ANALYST_PASSWORD") or (None if prod else "analyst123!"),
        viewer_password=os.getenv("VIEWER_PASSWORD") or (None if prod else "viewer123!"),
    )
