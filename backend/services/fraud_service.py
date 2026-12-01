"""Real-time fraud scoring: loads the trained model and scores one transaction.

Customer-history features (velocity, behavioural baseline, new device ...) are fetched
with SQL, using exactly the same definitions as the batch pipeline
(src/features/build_features.py). A parity test in tests/ keeps the two in step.
"""
from __future__ import annotations

import math
import threading
from pathlib import Path

from backend.core.config import get_settings
from backend.core.errors import ServiceUnavailableError
from src.detection.risk_engine import ALERT_MIN_SCORE, describe_reasons, score_frame
from src.features.build_features import empty_history, online_features
from src.features.feature_spec import NO_HISTORY_HOURS, WINDOW_24H
from src.ml.train import load_artifact

BIG_ID = 2 ** 62  # "after every stored transaction"

_cache: dict = {"path": None, "mtime": None, "artifact": None}
_lock = threading.Lock()

HISTORY_SQL = """
SELECT COUNT(*) AS prior_n,
       COALESCE(SUM(amount), 0) AS prior_sum,
       COALESCE(SUM(amount * amount), 0) AS prior_sum2,
       MAX(step) AS last_step,
       COALESCE(SUM(CASE WHEN step = :s THEN 1 ELSE 0 END), 0) AS n_1h,
       COALESCE(SUM(CASE WHEN step >= :lo THEN 1 ELSE 0 END), 0) AS n_24h,
       COALESCE(SUM(CASE WHEN step >= :lo THEN amount ELSE 0 END), 0) AS sum_24h
FROM transactions
WHERE name_orig = :o AND (step < :s OR (step = :s AND txn_id < :id))
"""

BENEFICIARY_SQL = """
SELECT COUNT(*) AS n FROM transactions
WHERE name_orig = :o AND name_dest = :d AND (step < :s OR (step = :s AND txn_id < :id))
"""


def get_artifact(path: Path | None = None) -> dict:
    path = Path(path or get_settings().model_path)
    if not path.exists():
        raise ServiceUnavailableError(
            f"Model file not found at {path}. Train one with: python -m src.ml.train --synthetic 120000")
    mtime = path.stat().st_mtime
    with _lock:
        if _cache["path"] != str(path) or _cache["mtime"] != mtime:
            _cache.update(path=str(path), mtime=mtime, artifact=load_artifact(path))
        return _cache["artifact"]


def model_loaded() -> bool:
    return _cache["artifact"] is not None


def fetch_history(db, tx: dict) -> tuple[dict, bool]:
    """History features for tx's sender from the database. Returns (history, customer_known)."""
    o = tx.get("name_orig")
    if not o:
        return empty_history(), False
    customer = db.fetch_one("SELECT country_code FROM customers WHERE customer_id = :o", {"o": o})
    step = int(tx["step"])
    p = {"o": o, "s": step, "id": int(tx.get("txn_id") or BIG_ID), "lo": step - WINDOW_24H}
    row = db.fetch_one(HISTORY_SQL, p) or {}
    n = int(row.get("prior_n") or 0)
    hist = empty_history()
    if n > 0:
        mean = float(row["prior_sum"]) / n
        var = float(row["prior_sum2"]) / n - mean ** 2
        hist.update(
            prior_txn_count=float(n),
            prior_amount_mean=mean,
            prior_amount_std=math.sqrt(max(var, 0.0)) if n > 1 else 0.0,
            hours_since_prev=float(step - int(row["last_step"])),
        )
    hist.update(txn_count_1h=float(row.get("n_1h") or 0), txn_count_24h=float(row.get("n_24h") or 0),
                amount_sum_24h=float(row.get("sum_24h") or 0))

    dest = tx.get("name_dest")
    if dest:
        seen = db.fetch_one(BENEFICIARY_SQL, {**p, "d": dest})["n"]
        hist["is_new_beneficiary"] = 0.0 if int(seen) > 0 else 1.0
    device = tx.get("device_id")
    if device and customer is not None:
        known = db.fetch_one("SELECT 1 AS x FROM customer_devices WHERE customer_id = :o AND device_id = :d",
                             {"o": o, "d": device})
        hist["is_new_device"] = 0.0 if known else 1.0
    ip = tx.get("ip_country")
    if ip and customer is not None and customer.get("country_code"):
        hist["is_foreign_ip"] = 1.0 if ip != customer["country_code"] else 0.0
    return hist, customer is not None


def _normalise(db, p: dict) -> dict:
    tx = dict(p)
    ttype = tx["type"]
    amount = float(tx["amount"])
    old_o = float(tx["old_balance_org"])
    if tx.get("new_balance_org") is None:
        tx["new_balance_org"] = old_o + amount if ttype == "CASH_IN" else max(old_o - amount, 0.0)
    old_d = float(tx.get("old_balance_dest") or 0.0)
    tx["old_balance_dest"] = old_d
    if tx.get("new_balance_dest") is None:
        tx["new_balance_dest"] = old_d + amount if ttype in ("TRANSFER", "CASH_OUT") else old_d
    if not tx.get("name_dest"):
        tx["name_dest"] = "M_UNKNOWN" if ttype in ("PAYMENT", "DEBIT", "CASH_IN") else "C_UNKNOWN"
    if tx.get("step") is None:
        row = db.fetch_one("SELECT MAX(step) AS m FROM transactions")
        tx["step"] = int(row["m"]) if row and row["m"] is not None else 0
    return tx


def predict(db, payload: dict) -> dict:
    artifact = get_artifact()
    tx = _normalise(db, payload)
    history, known = fetch_history(db, tx)
    for key in ("txn_count_1h", "txn_count_24h", "is_new_device", "is_foreign_ip", "is_new_beneficiary"):
        if payload.get(key) is not None:
            history[key] = float(payload[key])
    feats = online_features(tx, history)
    if payload.get("amount_zscore") is not None:
        feats.loc[:, "amount_zscore"] = float(payload["amount_zscore"])
    res = score_frame(feats, artifact).iloc[0]
    return {
        "fraud_probability": round(float(res["fraud_probability"]), 4),
        "anomaly_score": round(float(res["anomaly_score"]), 4),
        "rule_score": round(float(res["rule_score"]), 4),
        "risk_score": round(float(res["risk_score"]), 2),
        "risk_band": str(res["risk_band"]),
        "cluster_id": int(res["cluster_id"]),
        "is_alert": bool(res["risk_score"] >= ALERT_MIN_SCORE),
        "model_flag": bool(res["fraud_probability"] >= artifact["decision_threshold"]),
        "reasons": describe_reasons(list(res["reason_codes"])),
        "reason_codes": list(res["reason_codes"]),
        "customer_known": known,
        "features": {k: round(float(v), 4) for k, v in feats.iloc[0].items()},
    }


def model_metrics() -> dict:
    a = get_artifact()
    return {
        "metrics": a["metrics"],
        "trained_at": a["trained_at"],
        "versions": a["versions"],
        "feature_columns": a["feature_columns"],
        "decision_threshold": a["decision_threshold"],
    }
