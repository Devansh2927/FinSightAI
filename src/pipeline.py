"""End-to-end pipeline: data -> database -> features -> models -> risk scores -> alerts.

    python -m src.pipeline --rows 200000                       # synthetic data, local SQLite
    python -m src.pipeline --csv data/raw/PS_*.csv --sample 200000   # real PaySim
    python -m src.pipeline --db postgresql://user:pass@host/db --rows 200000 --reset

Run it once to populate a database; the API and dashboards then only read from it.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

from backend.core.config import get_settings
from backend.database.connection import create_database
from backend.database.init_db import init_db, reset_data, seed_users
from src.detection.risk_engine import ALERT_MIN_SCORE, score_frame
from src.features.build_features import build_features
from src.features.feature_spec import FEATURE_COLUMNS
from src.ingestion.generate_data import generate_dataset
from src.ingestion.load_to_db import derive_reference_tables, load_tables, read_paysim_csv
from src.ml.train import DEFAULT_MODEL_PATH, load_artifact, save_artifact, train_models

SCORE_CHUNK = 100_000


def _log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def score_and_store(db, tx: pd.DataFrame, feats: pd.DataFrame, artifact: dict) -> dict[str, int]:
    """Score every transaction; write risk_scores and (for MEDIUM and above) alerts."""
    n_scores = n_alerts = 0
    for start in range(0, len(tx), SCORE_CHUNK):
        sl = slice(start, start + SCORE_CHUNK)
        f = feats.iloc[sl]
        ids = tx["txn_id"].iloc[sl].to_numpy()
        res = score_frame(f, artifact)
        scores = res[["fraud_probability", "anomaly_score", "rule_score", "risk_score", "risk_band", "cluster_id"]].copy()
        scores.insert(0, "txn_id", ids)
        db.write_df(scores, "risk_scores")
        n_scores += len(scores)
        flagged = (res["risk_score"] >= ALERT_MIN_SCORE).to_numpy()
        if flagged.any():
            alerts = pd.DataFrame({
                "txn_id": ids[flagged],
                "risk_score": res["risk_score"].to_numpy()[flagged],
                "risk_band": res["risk_band"].to_numpy()[flagged],
                "reason_codes": ["|".join(c) for c in res["reason_codes"].to_numpy(dtype=object)[flagged]],
                "status": "OPEN",
            })
            db.write_df(alerts, "alerts")
            n_alerts += len(alerts)
    return {"risk_scores": n_scores, "alerts": n_alerts}


def run_pipeline(db, *, rows: int = 200_000, fraud_rate: float = 0.01, seed: int = 42,
                 csv: str | Path | None = None, sample: int | None = None, reset: bool = False,
                 skip_train: bool = False, paysim_like: bool = False, model_path: Path = DEFAULT_MODEL_PATH, fast: bool = False,
                 settings=None) -> dict:
    init_db(db)
    existing = db.fetch_one("SELECT COUNT(*) AS n FROM transactions")["n"]
    if existing and not reset:
        raise SystemExit(f"Database already holds {existing:,} transactions. Re-run with --reset to replace them.")
    if existing:
        _log("Resetting transactional tables ...")
        reset_data(db)

    if csv:
        _log(f"Reading PaySim file {csv} ...")
        tables = derive_reference_tables(read_paysim_csv(csv, sample=sample, seed=seed))
    elif paysim_like:
        from src.ingestion.generate_paysim_like import generate_paysim_like
        from src.ingestion.load_to_db import prepare_paysim_frame
        _log(f"Generating {rows:,} PaySim-style transactions ...")
        tables = derive_reference_tables(prepare_paysim_frame(generate_paysim_like(rows, fraud_rate, seed), seed=seed))
    else:
        _log(f"Generating {rows:,} synthetic transactions ...")
        tables = generate_dataset(rows, fraud_rate, seed)
    tx = tables["transactions"]
    _log(f"Loading {len(tx):,} transactions (fraud rate {tx['is_fraud'].mean():.2%}) ...")
    counts = load_tables(db, tables)

    _log("Building features ...")
    feats = build_features(tx, tables["customers"], tables["customer_devices"])
    feature_rows = feats.copy()
    feature_rows.insert(0, "txn_id", tx["txn_id"].to_numpy())
    db.write_df(feature_rows, "txn_features")

    if skip_train and Path(model_path).exists():
        _log("Loading existing model ...")
        artifact = load_artifact(model_path)
    else:
        _log("Training models (time-based split) ...")
        artifact = train_models(feats, tx["is_fraud"].to_numpy(), tx["step"].to_numpy(), seed, fast)
        save_artifact(artifact, model_path)
        ens = artifact["metrics"]["test"]["ensemble_calibrated"]
        _log(f"Held-out test: PR-AUC {ens['average_precision']:.3f}, precision {ens['precision']:.3f}, "
             f"recall {ens['recall']:.3f}")

    _log("Scoring all transactions and raising alerts ...")
    counts.update(score_and_store(db, tx, feats, artifact))
    seed_users(db, settings or get_settings())
    _log(f"Done: {counts}")
    return {"counts": counts, "metrics": artifact["metrics"]}


def main() -> None:
    ap = argparse.ArgumentParser(description="FinSight AI data + model pipeline")
    ap.add_argument("--db", default=None, help="database URL (default: DATABASE_URL env or local SQLite)")
    ap.add_argument("--rows", type=int, default=200_000, help="synthetic rows to generate")
    ap.add_argument("--fraud-rate", type=float, default=0.01)
    ap.add_argument("--csv", default=None, help="path to the real PaySim CSV instead of synthetic data")
    ap.add_argument("--sample", type=int, default=None, help="with --csv: keep all fraud + legit rows up to N total")
    ap.add_argument("--paysim-like", action="store_true", help="generate PaySim-style rows (matches the model from train_paysim)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--reset", action="store_true", help="replace existing transactional data")
    ap.add_argument("--skip-train", action="store_true", help="reuse models/fraud_model.joblib")
    ap.add_argument("--fast", action="store_true", help="smaller models (quick demo / CI)")
    a = ap.parse_args()
    db = create_database(a.db or get_settings().database_url)
    run_pipeline(db, rows=a.rows, fraud_rate=a.fraud_rate, seed=a.seed, csv=a.csv, sample=a.sample,
                 reset=a.reset, skip_train=a.skip_train, paysim_like=a.paysim_like, fast=a.fast)


if __name__ == "__main__":
    main()
