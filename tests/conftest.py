"""Shared fixtures. One small pipeline run (synthetic data) is reused by all tests."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def env(tmp_path_factory):
    """Run the whole pipeline once on a small file-based SQLite database."""
    from backend.database.sqlite_db import SqliteDatabase
    from src.pipeline import run_pipeline

    folder = tmp_path_factory.mktemp("finsight")
    db_path, model_path = folder / "test.db", folder / "model.joblib"
    db = SqliteDatabase(f"sqlite:///{db_path}")
    result = run_pipeline(db, rows=12_000, fraud_rate=0.03, fast=True, model_path=model_path)
    return {"db": db, "db_url": f"sqlite:///{db_path}", "model_path": model_path, "result": result}


@pytest.fixture(scope="session")
def db(env):
    return env["db"]


@pytest.fixture(scope="session")
def artifact(env):
    from src.ml.train import load_artifact

    return load_artifact(env["model_path"])
