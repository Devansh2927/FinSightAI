"""Customer lookups and customer-level risk profile."""
from __future__ import annotations

from backend.core.errors import NotFoundError
from src.detection.risk_engine import band_for


def list_customers(db, *, search: str | None = None, risk_segment: str | None = None,
                   limit: int = 50, offset: int = 0) -> dict:
    where: list[str] = []
    params: dict = {}
    if search:
        s = search.strip()
        where.append("(customer_id LIKE :id_prefix OR LOWER(full_name) LIKE :name_part)")
        params["id_prefix"] = s.upper() + "%"
        params["name_part"] = "%" + s.lower() + "%"
    if risk_segment:
        where.append("risk_segment = :seg"); params["seg"] = risk_segment.upper()
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    total = db.fetch_one(f"SELECT COUNT(*) AS n FROM customers {clause}", params)["n"]
    items = db.fetch_all(
        "SELECT customer_id, full_name, country_code, kyc_level, risk_segment FROM customers "
        f"{clause} ORDER BY customer_id LIMIT :limit OFFSET :offset",
        {**params, "limit": limit, "offset": offset})
    return {"total": int(total), "limit": limit, "offset": offset, "items": items}


def customer_risk_profile(db, customer_id: str) -> dict:
    customer = db.fetch_one("SELECT * FROM customers WHERE customer_id = :c", {"c": customer_id})
    if customer is None:
        raise NotFoundError(f"Customer {customer_id} not found")
    activity = db.fetch_one(
        "SELECT COUNT(*) AS txn_count, COALESCE(SUM(amount), 0) AS total_amount, "
        "COALESCE(SUM(is_fraud), 0) AS labelled_fraud, MIN(step) AS first_step, MAX(step) AS last_step "
        "FROM transactions WHERE name_orig = :c", {"c": customer_id})
    top = db.fetch_all(
        "SELECT r.risk_score FROM risk_scores r JOIN transactions t ON t.txn_id = r.txn_id "
        "WHERE t.name_orig = :c ORDER BY r.risk_score DESC LIMIT 5", {"c": customer_id})
    scores = [float(r["risk_score"]) for r in top]
    risk_score = round(0.6 * scores[0] + 0.4 * (sum(scores) / len(scores)), 2) if scores else 0.0
    alerts = db.fetch_all(
        "SELECT a.alert_id, a.txn_id, a.risk_score, a.risk_band, a.status, a.reason_codes, t.type, t.amount, t.step "
        "FROM alerts a JOIN transactions t ON t.txn_id = a.txn_id WHERE t.name_orig = :c "
        "ORDER BY a.risk_score DESC LIMIT 10", {"c": customer_id})
    for a in alerts:
        a["reason_codes"] = [c for c in (a.get("reason_codes") or "").split("|") if c]
    by_band = db.fetch_all(
        "SELECT r.risk_band, COUNT(*) AS n FROM risk_scores r JOIN transactions t ON t.txn_id = r.txn_id "
        "WHERE t.name_orig = :c GROUP BY r.risk_band", {"c": customer_id})
    devices = db.fetch_one("SELECT COUNT(*) AS n FROM customer_devices WHERE customer_id = :c", {"c": customer_id})
    return {
        "customer": customer,
        "activity": {k: (float(v) if k == "total_amount" else v) for k, v in activity.items()},
        "customer_risk_score": risk_score,
        "customer_risk_band": str(band_for([risk_score])[0]),
        "method": "0.6 x highest transaction risk + 0.4 x mean of the five highest",
        "transactions_by_band": {r["risk_band"]: int(r["n"]) for r in by_band},
        "registered_devices": int(devices["n"]),
        "recent_alerts": alerts,
    }
