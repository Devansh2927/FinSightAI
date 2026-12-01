from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_current_user, get_db
from backend.services import risk_service

router = APIRouter(prefix="/customers", tags=["Customers"], dependencies=[Depends(get_current_user)])


@router.get("", summary="Search customers")
def list_customers(
    search: str | None = Query(None, description="Customer id prefix or part of the name"),
    risk_segment: str | None = Query(None, description="LOW, MEDIUM or HIGH"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
):
    return risk_service.list_customers(db, search=search, risk_segment=risk_segment, limit=limit, offset=offset)


@router.get("/{customer_id}/risk", summary="Customer risk profile")
def customer_risk(customer_id: str, db=Depends(get_db)):
    return risk_service.customer_risk_profile(db, customer_id)
