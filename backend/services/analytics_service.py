"""Dashboard aggregates. All SQL is portable between PostgreSQL and SQLite."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

from src.ingestion.reference_data import DEFAULT_START_DATE


def _f(value) -> float:
    return float(value) if value is not None else 0.0


def overview(db) -> dict:
    t = db.fetch_one(
        "SELECT COUNT(*) AS total_transactions, COALESCE(SUM(amount), 0) AS total_amount, "
        "COALESCE(SUM(is_fraud), 0) AS labelled_fraud, "
        "COALESCE(SUM(CASE WHEN is_fraud = 1 THEN amount ELSE 0 END), 0) AS fraud_amount FROM transactions")
    customers = db.fetch_one("SELECT COUNT(*) AS n FROM customers")["n"]
    a = db.fetch_one(
        "SELECT COUNT(*) AS total_alerts, "
        "COALESCE(SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END), 0) AS open_alerts, "
        "COALESCE(SUM(CASE WHEN status = 'UNDER_INVESTIGATION' THEN 1 ELSE 0 END), 0) AS under_investigation, "
        "COALESCE(SUM(CASE WHEN risk_band IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END), 0) AS high_risk_alerts "
        "FROM alerts")
    hr_customers = db.fetch_one(
        "SELECT COUNT(DISTINCT t.name_orig) AS n FROM alerts a JOIN transactions t ON t.txn_id = a.txn_id "
        "WHERE a.risk_band IN ('HIGH', 'CRITICAL')")["n"]
    hit = db.fetch_one(
        "SELECT COUNT(*) AS flagged, COALESCE(SUM(t.is_fraud), 0) AS true_fraud "
        "FROM alerts a JOIN transactions t ON t.txn_id = a.txn_id WHERE a.risk_band IN ('HIGH', 'CRITICAL')")
    total = int(t["total_transactions"])
    fraud = int(t["labelled_fraud"])
    flagged, caught = int(hit["flagged"]), int(hit["true_fraud"])
    return {
        "total_transactions": total,
        "total_amount": _f(t["total_amount"]),
        "labelled_fraud_transactions": fraud,
        "fraud_rate": fraud / total if total else 0.0,
        "fraud_amount": _f(t["fraud_amount"]),
        "customers": int(customers),
        "total_alerts": int(a["total_alerts"]),
        "open_alerts": int(a["open_alerts"]),
        "under_investigation": int(a["under_investigation"]),
        "high_risk_alerts": int(a["high_risk_alerts"]),
        "high_risk_customers": int(hr_customers),
        "high_risk_precision": caught / flagged if flagged else 0.0,
        "fraud_recall_high_risk": caught / fraud if fraud else 0.0,
        "note": "Precision and recall use the dataset's fraud labels and include the model's training "
                "period; held-out metrics are under /model/metrics.",
    }


def daily_trend(db) -> list[dict]:
    rows = db.fetch_all(
        "SELECT step / 24 AS day_no, COUNT(*) AS txn_count, COALESCE(SUM(amount), 0) AS amount, "
        "COALESCE(SUM(is_fraud), 0) AS fraud_count FROM transactions GROUP BY step / 24 ORDER BY day_no")
    start = pd.Timestamp(DEFAULT_START_DATE)
    return [{
        "day": int(r["day_no"]), "date": (start + timedelta(days=int(r["day_no"]))).date().isoformat(),
        "txn_count": int(r["txn_count"]), "amount": _f(r["amount"]), "fraud_count": int(r["fraud_count"]),
        "fraud_rate": int(r["fraud_count"]) / int(r["txn_count"]) if r["txn_count"] else 0.0,
    } for r in rows]


def hourly_pattern(db) -> list[dict]:
    rows = db.fetch_all(
        "SELECT step % 24 AS hr, COUNT(*) AS txn_count, COALESCE(SUM(is_fraud), 0) AS fraud_count "
        "FROM transactions GROUP BY step % 24 ORDER BY hr")
    return [{"hour": int(r["hr"]), "txn_count": int(r["txn_count"]), "fraud_count": int(r["fraud_count"])}
            for r in rows]


def by_type(db) -> list[dict]:
    rows = db.fetch_all(
        "SELECT type, COUNT(*) AS txn_count, COALESCE(SUM(amount), 0) AS amount, "
        "COALESCE(SUM(is_fraud), 0) AS fraud_count FROM transactions GROUP BY type ORDER BY txn_count DESC")
    return [{"type": r["type"], "txn_count": int(r["txn_count"]), "amount": _f(r["amount"]),
             "fraud_count": int(r["fraud_count"])} for r in rows]


def risk_bands(db) -> list[dict]:
    rows = db.fetch_all("SELECT risk_band, COUNT(*) AS n FROM risk_scores GROUP BY risk_band")
    order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    return sorted(({"risk_band": r["risk_band"], "count": int(r["n"])} for r in rows),
                  key=lambda r: order.get(r["risk_band"], 9))


def geo_risk(db) -> list[dict]:
    rows = db.fetch_all(
        "SELECT t.ip_country AS country_code, COALESCE(c.country_name, t.ip_country) AS country_name, "
        "COALESCE(c.risk_tier, 1) AS risk_tier, COUNT(*) AS txn_count, "
        "COALESCE(SUM(t.is_fraud), 0) AS fraud_count "
        "FROM transactions t LEFT JOIN country_ref c ON c.country_code = t.ip_country "
        "WHERE t.ip_country IS NOT NULL "
        "GROUP BY t.ip_country, c.country_name, c.risk_tier ORDER BY txn_count DESC")
    return [{"country_code": r["country_code"], "country_name": r["country_name"],
             "risk_tier": int(r["risk_tier"]), "txn_count": int(r["txn_count"]),
             "fraud_count": int(r["fraud_count"]),
             "fraud_rate": int(r["fraud_count"]) / int(r["txn_count"]) if r["txn_count"] else 0.0}
            for r in rows]


def top_risk_customers(db, limit: int = 10) -> list[dict]:
    rows = db.fetch_all(
        "SELECT t.name_orig AS customer_id, MAX(r.risk_score) AS max_risk, COUNT(*) AS flagged_txns, "
        "COALESCE(SUM(t.is_fraud), 0) AS labelled_fraud "
        "FROM risk_scores r JOIN transactions t ON t.txn_id = r.txn_id "
        "WHERE r.risk_band <> 'LOW' GROUP BY t.name_orig ORDER BY max_risk DESC, flagged_txns DESC LIMIT :n",
        {"n": limit})
    return [{"customer_id": r["customer_id"], "max_risk": _f(r["max_risk"]),
             "flagged_txns": int(r["flagged_txns"]), "labelled_fraud": int(r["labelled_fraud"])} for r in rows]
