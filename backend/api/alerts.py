from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_current_user, get_db
from backend.services import alert_service

router = APIRouter(prefix="/fraud-alerts", tags=["Fraud alerts"], dependencies=[Depends(get_current_user)])

AlertStatus = Literal["OPEN", "UNDER_INVESTIGATION", "CLOSED_FRAUD", "CLOSED_FALSE_POSITIVE"]
RiskBand = Literal["MEDIUM", "HIGH", "CRITICAL"]


@router.get("", summary="Alert queue, highest risk first")
def list_alerts(
    status: AlertStatus | None = None,
    risk_band: RiskBand | None = None,
    min_score: float | None = Query(None, ge=0, le=100),
    customer_id: str | None = None,
    order_by: Literal["risk_score", "created_at", "alert_id"] = "risk_score",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
):
    return alert_service.list_alerts(db, status=status, risk_band=risk_band, min_score=min_score,
                                     customer_id=customer_id, order_by=order_by, limit=limit, offset=offset)


@router.get("/summary", summary="Alert counts by status and band")
def alert_summary(db=Depends(get_db)):
    return alert_service.alert_summary(db)
