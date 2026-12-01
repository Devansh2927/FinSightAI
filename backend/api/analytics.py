from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_current_user, get_db
from backend.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics"], dependencies=[Depends(get_current_user)])


@router.get("/overview", summary="Dashboard KPIs")
def overview(db=Depends(get_db)):
    return analytics_service.overview(db)


@router.get("/trends", summary="Daily transactions, fraud and value")
def trends(db=Depends(get_db)):
    return analytics_service.daily_trend(db)


@router.get("/hourly", summary="Activity by hour of day")
def hourly(db=Depends(get_db)):
    return analytics_service.hourly_pattern(db)


@router.get("/by-type", summary="Volume and fraud by transaction type")
def by_type(db=Depends(get_db)):
    return analytics_service.by_type(db)


@router.get("/risk-bands", summary="Transactions per risk band")
def risk_bands(db=Depends(get_db)):
    return analytics_service.risk_bands(db)


@router.get("/geo", summary="Volume and fraud by IP country")
def geo(db=Depends(get_db)):
    return analytics_service.geo_risk(db)


@router.get("/top-risk-customers", summary="Customers with the highest-risk transactions")
def top_risk_customers(limit: int = Query(10, ge=1, le=100), db=Depends(get_db)):
    return analytics_service.top_risk_customers(db, limit)
