"""Transaction queries (read-only)."""
from __future__ import annotations

from backend.core.errors import NotFoundError

ORDER_COLUMNS = {
    "txn_id": "t.txn_id", "amount": "t.amount", "step": "t.step", "risk_score": "r.risk_score",
}

LIST_COLUMNS = (
    "t.txn_id, t.step, t.txn_ts, t.type, t.amount, t.name_orig, t.name_dest, t.channel, "
    "t.ip_country, t.is_fraud, r.risk_score, r.risk_band, r.fraud_probability"
)


def list_transactions(db, *, type: str | None = None, name_orig: str | None = None,
                      is_fraud: bool | None = None, min_amount: float | None = None,
                      risk_band: str | None = None, min_risk: float | None = None,
                      order_by: str = "txn_id", descending: bool = True,
                      limit: int = 50, offset: int = 0) -> dict:
    where: list[str] = []
    params: dict = {}
    if type:
        where.append("t.type = :type"); params["type"] = type
    if name_orig:
        where.append("t.name_orig = :name_orig"); params["name_orig"] = name_orig
    if is_fraud is not None:
        where.append("t.is_fraud = :is_fraud"); params["is_fraud"] = int(is_fraud)
    if min_amount is not None:
        where.append("t.amount >= :min_amount"); params["min_amount"] = min_amount
    if risk_band:
        where.append("r.risk_band = :risk_band"); params["risk_band"] = risk_band
    if min_risk is not None:
        where.append("r.risk_score >= :min_risk"); params["min_risk"] = min_risk
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    order_col = ORDER_COLUMNS.get(order_by, "t.txn_id")
    direction = "DESC" if descending else "ASC"
    base = "FROM transactions t LEFT JOIN risk_scores r ON r.txn_id = t.txn_id"
    total = db.fetch_one(f"SELECT COUNT(*) AS n {base} {clause}", params)["n"]
    items = db.fetch_all(
        f"SELECT {LIST_COLUMNS} {base} {clause} ORDER BY {order_col} {direction}, t.txn_id DESC "
        "LIMIT :limit OFFSET :offset",
        {**params, "limit": limit, "offset": offset})
    return {"total": int(total), "limit": limit, "offset": offset, "items": items}


def get_transaction(db, txn_id: int) -> dict:
    txn = db.fetch_one("SELECT * FROM transactions WHERE txn_id = :id", {"id": txn_id})
    if txn is None:
        raise NotFoundError(f"Transaction {txn_id} not found")
    risk = db.fetch_one("SELECT * FROM risk_scores WHERE txn_id = :id", {"id": txn_id})
    alert = db.fetch_one("SELECT * FROM alerts WHERE txn_id = :id", {"id": txn_id})
    if alert:
        alert["reason_codes"] = [c for c in (alert.get("reason_codes") or "").split("|") if c]
        alert["investigation"] = db.fetch_one(
            "SELECT * FROM investigations WHERE alert_id = :a ORDER BY investigation_id DESC LIMIT 1",
            {"a": alert["alert_id"]})
    features = db.fetch_one("SELECT * FROM txn_features WHERE txn_id = :id", {"id": txn_id})
    if features:
        features.pop("txn_id", None)
    return {"transaction": txn, "risk": risk, "alert": alert, "features": features}
