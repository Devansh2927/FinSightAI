"""Alert queue and investigation workflow.

Alert status:          OPEN -> UNDER_INVESTIGATION -> CLOSED_FRAUD | CLOSED_FALSE_POSITIVE
Investigation status:  OPEN -> IN_PROGRESS -> ESCALATED -> CLOSED
A decision of CONFIRMED_FRAUD or FALSE_POSITIVE closes both; ESCALATED keeps both open.
"""
from __future__ import annotations

from backend.core.errors import BadRequestError, ConflictError, NotFoundError

ALERT_ORDER = {"risk_score": "a.risk_score", "created_at": "a.created_at", "alert_id": "a.alert_id"}
INVESTIGATION_STATUSES = {"OPEN", "IN_PROGRESS", "ESCALATED", "CLOSED"}
DECISIONS = {"CONFIRMED_FRAUD", "FALSE_POSITIVE", "ESCALATED"}
DECISION_TO_ALERT_STATUS = {"CONFIRMED_FRAUD": "CLOSED_FRAUD", "FALSE_POSITIVE": "CLOSED_FALSE_POSITIVE"}


def _split_codes(row: dict) -> dict:
    row["reason_codes"] = [c for c in (row.get("reason_codes") or "").split("|") if c]
    return row


def list_alerts(db, *, status: str | None = None, risk_band: str | None = None,
                min_score: float | None = None, customer_id: str | None = None,
                order_by: str = "risk_score", limit: int = 50, offset: int = 0) -> dict:
    where: list[str] = []
    params: dict = {}
    if status:
        where.append("a.status = :status"); params["status"] = status
    if risk_band:
        where.append("a.risk_band = :band"); params["band"] = risk_band
    if min_score is not None:
        where.append("a.risk_score >= :min_score"); params["min_score"] = min_score
    if customer_id:
        where.append("t.name_orig = :cust"); params["cust"] = customer_id
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    base = "FROM alerts a JOIN transactions t ON t.txn_id = a.txn_id"
    total = db.fetch_one(f"SELECT COUNT(*) AS n {base} {clause}", params)["n"]
    order_col = ALERT_ORDER.get(order_by, "a.risk_score")
    rows = db.fetch_all(
        "SELECT a.alert_id, a.txn_id, a.risk_score, a.risk_band, a.reason_codes, a.status, a.created_at, "
        "t.type, t.amount, t.name_orig, t.name_dest, t.step, t.is_fraud "
        f"{base} {clause} ORDER BY {order_col} DESC, a.alert_id DESC LIMIT :limit OFFSET :offset",
        {**params, "limit": limit, "offset": offset})
    return {"total": int(total), "limit": limit, "offset": offset, "items": [_split_codes(r) for r in rows]}


def alert_summary(db) -> dict:
    rows = db.fetch_all("SELECT status, risk_band, COUNT(*) AS n FROM alerts GROUP BY status, risk_band")
    return {"by_status_and_band": rows}


def create_investigation(db, alert_id: int, created_by: str, assigned_to: str | None = None,
                         notes: str | None = None) -> dict:
    alert = db.fetch_one("SELECT alert_id, status FROM alerts WHERE alert_id = :a", {"a": alert_id})
    if alert is None:
        raise NotFoundError(f"Alert {alert_id} not found")
    if alert["status"] in DECISION_TO_ALERT_STATUS.values():
        raise ConflictError(f"Alert {alert_id} is already closed")
    open_inv = db.fetch_one(
        "SELECT investigation_id FROM investigations WHERE alert_id = :a AND status <> 'CLOSED'", {"a": alert_id})
    if open_inv:
        raise ConflictError(
            f"Alert {alert_id} already has an open investigation (#{open_inv['investigation_id']})")
    results = db.execute_batch([
        ("INSERT INTO investigations (alert_id, assigned_to, status, notes, created_by) "
         "VALUES (:a, :assignee, 'OPEN', :notes, :by) RETURNING investigation_id",
         {"a": alert_id, "assignee": assigned_to, "notes": notes, "by": created_by}),
        ("UPDATE alerts SET status = 'UNDER_INVESTIGATION', updated_at = CURRENT_TIMESTAMP WHERE alert_id = :a",
         {"a": alert_id}),
    ])
    return get_investigation(db, int(results[0]["investigation_id"]))


def get_investigation(db, investigation_id: int) -> dict:
    row = db.fetch_one("SELECT * FROM investigations WHERE investigation_id = :i", {"i": investigation_id})
    if row is None:
        raise NotFoundError(f"Investigation {investigation_id} not found")
    return row


def list_investigations(db, *, status: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    where, params = "", {}
    if status:
        where, params = "WHERE i.status = :status", {"status": status}
    total = db.fetch_one(f"SELECT COUNT(*) AS n FROM investigations i {where}", params)["n"]
    rows = db.fetch_all(
        "SELECT i.*, a.risk_score, a.risk_band, t.name_orig, t.amount, t.type "
        "FROM investigations i JOIN alerts a ON a.alert_id = i.alert_id "
        "JOIN transactions t ON t.txn_id = a.txn_id "
        f"{where} ORDER BY i.updated_at DESC, i.investigation_id DESC LIMIT :limit OFFSET :offset",
        {**params, "limit": limit, "offset": offset})
    return {"total": int(total), "limit": limit, "offset": offset, "items": rows}


def update_investigation(db, investigation_id: int, *, status: str | None = None,
                         decision: str | None = None, notes: str | None = None,
                         assigned_to: str | None = None) -> dict:
    current = get_investigation(db, investigation_id)
    if current["status"] == "CLOSED":
        raise ConflictError(f"Investigation {investigation_id} is closed and cannot be changed")
    if status is not None and status not in INVESTIGATION_STATUSES:
        raise BadRequestError(f"status must be one of {sorted(INVESTIGATION_STATUSES)}")
    if decision is not None and decision not in DECISIONS:
        raise BadRequestError(f"decision must be one of {sorted(DECISIONS)}")

    new_status = status
    if decision in DECISION_TO_ALERT_STATUS:
        new_status = "CLOSED"
    elif decision == "ESCALATED":
        new_status = "ESCALATED"
    if status == "CLOSED" and decision not in DECISION_TO_ALERT_STATUS:
        raise BadRequestError("Closing an investigation needs a decision: CONFIRMED_FRAUD or FALSE_POSITIVE")

    sets, params = ["updated_at = CURRENT_TIMESTAMP"], {"i": investigation_id}
    for column, value in (("status", new_status), ("decision", decision), ("notes", notes),
                          ("assigned_to", assigned_to)):
        if value is not None:
            sets.append(f"{column} = :{column}"); params[column] = value
    statements: list[tuple[str, dict | None]] = [
        (f"UPDATE investigations SET {', '.join(sets)} WHERE investigation_id = :i", params)]
    if decision in DECISION_TO_ALERT_STATUS:
        statements.append((
            "UPDATE alerts SET status = :s, updated_at = CURRENT_TIMESTAMP WHERE alert_id = :a",
            {"s": DECISION_TO_ALERT_STATUS[decision], "a": current["alert_id"]}))
    db.execute_batch(statements)
    return get_investigation(db, investigation_id)
