from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_current_user, get_db
from backend.services import transaction_service

router = APIRouter(prefix="/transactions", tags=["Transactions"], dependencies=[Depends(get_current_user)])

TxnType = Literal["TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]
RiskBand = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


@router.get("", summary="List transactions with filters")
def list_transactions(
    type: TxnType | None = Query(None, description="Transaction type"),
    customer_id: str | None = Query(None, description="Sender customer id"),
    is_fraud: bool | None = Query(None, description="Ground-truth fraud label"),
    min_amount: float | None = Query(None, ge=0),
    risk_band: RiskBand | None = None,
    min_risk: float | None = Query(None, ge=0, le=100),
    order_by: Literal["txn_id", "amount", "step", "risk_score"] = "txn_id",
    descending: bool = True,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
):
    return transaction_service.list_transactions(
        db, type=type, name_orig=customer_id, is_fraud=is_fraud, min_amount=min_amount,
        risk_band=risk_band, min_risk=min_risk, order_by=order_by, descending=descending,
        limit=limit, offset=offset)


@router.get("/{txn_id}", summary="Transaction detail with risk score, alert and features")
def get_transaction(txn_id: int, db=Depends(get_db)):
    return transaction_service.get_transaction(db, txn_id)
