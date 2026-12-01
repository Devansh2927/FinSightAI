import jwt
import pytest

from backend.core.config import get_settings
from backend.core.errors import BadRequestError, ConflictError, NotFoundError
from backend.core.security import create_access_token, decode_access_token, hash_password, verify_password
from backend.services import alert_service, analytics_service, fraud_service, risk_service, transaction_service


def test_password_hashing():
    h = hash_password("s3cret!")
    assert verify_password("s3cret!", h) and not verify_password("wrong", h)
    assert h != hash_password("s3cret!")  # salted
    assert not verify_password("x", "garbage")


def test_token_round_trip_and_tamper():
    s = get_settings()
    token = create_access_token("ann", "analyst", s)
    assert decode_access_token(token, s)["role"] == "analyst"
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(token + "x", s)


def test_transaction_listing_and_filters(db):
    page = transaction_service.list_transactions(db, risk_band="CRITICAL", order_by="risk_score", limit=5)
    assert page["total"] > 0 and len(page["items"]) <= 5
    assert all(i["risk_band"] == "CRITICAL" for i in page["items"])
    scores = [i["risk_score"] for i in page["items"]]
    assert scores == sorted(scores, reverse=True)
    only_transfers = transaction_service.list_transactions(db, type="TRANSFER", limit=10)
    assert all(i["type"] == "TRANSFER" for i in only_transfers["items"])


def test_transaction_detail_and_404(db):
    top = transaction_service.list_transactions(db, risk_band="CRITICAL", limit=1)["items"][0]
    detail = transaction_service.get_transaction(db, top["txn_id"])
    assert detail["alert"]["reason_codes"] and detail["features"]
    with pytest.raises(NotFoundError):
        transaction_service.get_transaction(db, 10 ** 9)


def test_customer_profile(db):
    cust = transaction_service.list_transactions(db, risk_band="CRITICAL", limit=1)["items"][0]["name_orig"]
    profile = risk_service.customer_risk_profile(db, cust)
    assert profile["customer_risk_score"] > 30 and profile["recent_alerts"]
    assert risk_service.list_customers(db, search=cust[:7], limit=3)["total"] >= 1
    with pytest.raises(NotFoundError):
        risk_service.customer_risk_profile(db, "C-nope")


def test_investigation_workflow(db):
    alert = alert_service.list_alerts(db, status="OPEN", risk_band="HIGH", limit=3)["items"][0]
    inv = alert_service.create_investigation(db, alert["alert_id"], "analyst", notes="look")
    assert inv["status"] == "OPEN"
    assert db.fetch_one("SELECT status FROM alerts WHERE alert_id = :a", {"a": alert["alert_id"]})["status"] == "UNDER_INVESTIGATION"
    with pytest.raises(ConflictError):
        alert_service.create_investigation(db, alert["alert_id"], "analyst")
    with pytest.raises(BadRequestError):
        alert_service.update_investigation(db, inv["investigation_id"], status="CLOSED")
    done = alert_service.update_investigation(db, inv["investigation_id"], decision="CONFIRMED_FRAUD")
    assert done["status"] == "CLOSED"
    assert db.fetch_one("SELECT status FROM alerts WHERE alert_id = :a", {"a": alert["alert_id"]})["status"] == "CLOSED_FRAUD"
    with pytest.raises(ConflictError):
        alert_service.update_investigation(db, inv["investigation_id"], notes="late")
    with pytest.raises(ConflictError):
        alert_service.create_investigation(db, alert["alert_id"], "analyst")


def test_escalation_keeps_case_open(db):
    alert = alert_service.list_alerts(db, status="OPEN", risk_band="CRITICAL", limit=1)["items"][0]
    inv = alert_service.create_investigation(db, alert["alert_id"], "analyst")
    esc = alert_service.update_investigation(db, inv["investigation_id"], decision="ESCALATED")
    assert esc["status"] == "ESCALATED"
    assert db.fetch_one("SELECT status FROM alerts WHERE alert_id = :a", {"a": alert["alert_id"]})["status"] == "UNDER_INVESTIGATION"


def test_analytics_are_consistent(db):
    ov = analytics_service.overview(db)
    assert ov["total_transactions"] == 12_000
    assert sum(r["txn_count"] for r in analytics_service.daily_trend(db)) == 12_000
    assert sum(r["txn_count"] for r in analytics_service.hourly_pattern(db)) == 12_000
    assert sum(r["txn_count"] for r in analytics_service.by_type(db)) == 12_000
    assert sum(r["count"] for r in analytics_service.risk_bands(db)) == 12_000
    assert 0 <= ov["high_risk_precision"] <= 1 and 0 <= ov["fraud_recall_high_risk"] <= 1
    assert analytics_service.top_risk_customers(db, 3)[0]["max_risk"] >= 30


def test_predict_service(db, env, monkeypatch):
    monkeypatch.setenv("MODEL_PATH", str(env["model_path"]))
    get_settings.cache_clear()
    try:
        risky = fraud_service.predict(db, dict(
            type="TRANSFER", amount=180_000.0, old_balance_org=190_000.0, name_dest="C9",
            is_new_device=True, is_foreign_ip=True, is_new_beneficiary=True, amount_zscore=6.0))
        calm = fraud_service.predict(db, dict(type="PAYMENT", amount=300.0, old_balance_org=40_000.0, name_dest="M1"))
    finally:
        get_settings.cache_clear()
    assert risky["risk_score"] > calm["risk_score"] and risky["is_alert"] and not calm["is_alert"]
    assert risky["reasons"] and set(risky["features"]) >= {"amount_log", "balance_drain_ratio"}


def test_predict_with_known_customer_uses_history(db, env, monkeypatch):
    monkeypatch.setenv("MODEL_PATH", str(env["model_path"]))
    get_settings.cache_clear()
    try:
        cust = db.fetch_one("SELECT name_orig FROM transactions GROUP BY name_orig HAVING COUNT(*) > 10 LIMIT 1")["name_orig"]
        res = fraud_service.predict(db, dict(type="PAYMENT", amount=100.0, old_balance_org=30_000.0, name_orig=cust, name_dest="M2000000001"))
    finally:
        get_settings.cache_clear()
    assert res["customer_known"] is True
    assert res["features"]["prior_txn_count"] > 10
