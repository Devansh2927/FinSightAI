"""Create tables (and, on PostgreSQL, reporting views); seed reference data and users."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from backend.core.config import ROOT_DIR, Settings
from backend.core.security import hash_password
from src.features.feature_spec import FEATURE_COLUMNS
from src.ingestion.reference_data import COUNTRIES

SCHEMA_FILE = ROOT_DIR / "database" / "schema.sql"
VIEWS_FILE = ROOT_DIR / "database" / "views.sql"

# Delete order respects foreign keys (children first).
DATA_TABLES = ["investigations", "alerts", "risk_scores", "txn_features", "transactions",
               "customer_devices", "devices", "merchants", "customers"]


def _statements(sql_text: str) -> list[str]:
    no_comments = "\n".join(line.split("--", 1)[0] for line in sql_text.splitlines())
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def render_schema(dialect: str) -> list[str]:
    auto_pk = "BIGSERIAL PRIMARY KEY" if dialect == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    feature_cols = ",\n    ".join(f"{c} DOUBLE PRECISION" for c in FEATURE_COLUMNS)
    # Strip comments first: the file header mentions the placeholders in prose.
    statements = _statements(SCHEMA_FILE.read_text())
    return [s.replace("{{AUTO_PK}}", auto_pk).replace("{{TXN_FEATURE_COLUMNS}}", feature_cols)
            for s in statements]


def init_db(db, with_views: bool = True) -> None:
    """Idempotent: safe to run on every start-up."""
    db.execute_batch([(s, None) for s in render_schema(db.dialect)])
    if with_views and db.dialect == "postgresql":
        db.execute_batch([(s, None) for s in _statements(VIEWS_FILE.read_text())])
    if not db.fetch_one("SELECT 1 AS x FROM country_ref LIMIT 1"):
        ref = pd.DataFrame(COUNTRIES, columns=["country_code", "country_name", "risk_tier", "share"])
        db.write_df(ref[["country_code", "country_name", "risk_tier"]], "country_ref")


def seed_users(db, settings: Settings) -> None:
    """Create the admin/analyst/viewer accounts if they do not exist yet."""
    wanted = [(settings.admin_username, settings.admin_password, "admin"),
              ("analyst", settings.analyst_password, "analyst"),
              ("viewer", settings.viewer_password, "viewer")]
    for username, password, role in wanted:
        if not password:
            continue
        if db.fetch_one("SELECT user_id FROM users WHERE username = :u", {"u": username}):
            continue
        db.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (:u, :h, :r)",
            {"u": username, "h": hash_password(password), "r": role})


def reset_data(db) -> None:
    """Delete all transactional data (keeps users and reference countries)."""
    db.execute_batch([(f"DELETE FROM {t}", None) for t in DATA_TABLES])
