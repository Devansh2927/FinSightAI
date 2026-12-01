from backend.database.init_db import init_db, render_schema, seed_users
from backend.database.sqlite_db import SqliteDatabase
from backend.core.config import get_settings
from backend.core.security import verify_password
from src.features.feature_spec import FEATURE_COLUMNS
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_schema_covers_every_feature():
    ddl = " ".join(render_schema("sqlite"))
    for col in FEATURE_COLUMNS:
        assert f"{col} DOUBLE PRECISION" in ddl


def test_postgres_schema_uses_bigserial():
    ddl = " ".join(render_schema("postgresql"))
    assert "BIGSERIAL PRIMARY KEY" in ddl and "AUTOINCREMENT" not in ddl


def test_init_is_idempotent():
    db = SqliteDatabase("sqlite:///:memory:")
    init_db(db)
    init_db(db)
    assert db.fetch_one("SELECT COUNT(*) AS n FROM country_ref")["n"] == 10


def test_foreign_keys_hold_after_pipeline(db):
    assert db._conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_row_counts_line_up(db):
    n = lambda t: db.fetch_one(f"SELECT COUNT(*) AS n FROM {t}")["n"]
    assert n("transactions") == n("txn_features") == n("risk_scores") == 12_000
    assert 0 < n("alerts") < n("transactions")


def test_users_are_seeded_with_hashed_passwords(db):
    row = db.fetch_one("SELECT password_hash FROM users WHERE username = 'analyst'")
    assert row["password_hash"].startswith("pbkdf2_sha256$")
    assert verify_password(get_settings().analyst_password, row["password_hash"])
    seed_users(db, get_settings())  # second run must not duplicate
    assert db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"] == 3


def test_reporting_views_are_valid_sql(db):
    """views.sql is PostgreSQL syntax; with one keyword swapped it must also run on SQLite."""
    text = (ROOT / "database" / "views.sql").read_text().replace("CREATE OR REPLACE VIEW", "CREATE VIEW")
    from backend.database.init_db import _statements
    db.execute_batch([(s, None) for s in _statements(text)])
    for view in ("v_transactions_enriched", "v_daily_summary", "v_hourly_pattern", "v_geo_risk",
                 "v_high_risk_customers", "v_alert_queue"):
        assert db.fetch_all(f"SELECT * FROM {view} LIMIT 3") is not None
    daily = db.fetch_all("SELECT SUM(txn_count) AS n FROM v_daily_summary")[0]["n"]
    assert daily == 12_000
