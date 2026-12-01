from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, status

from backend.api.deps import ANALYST_OR_ADMIN, get_current_user, get_db
from backend.schemas.alert import InvestigationCreate, InvestigationUpdate
from backend.services import alert_service

router = APIRouter(prefix="/investigations", tags=["Investigations"])


@router.get("", summary="List investigations", dependencies=[Depends(get_current_user)])
def list_investigations(
    status: Literal["OPEN", "IN_PROGRESS", "ESCALATED", "CLOSED"] | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
):
    return alert_service.list_investigations(db, status=status, limit=limit, offset=offset)


@router.get("/{investigation_id}", summary="Investigation detail", dependencies=[Depends(get_current_user)])
def get_investigation(investigation_id: int, db=Depends(get_db)):
    return alert_service.get_investigation(db, investigation_id)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Open an investigation on an alert")
def create_investigation(body: InvestigationCreate, user: dict = Depends(ANALYST_OR_ADMIN), db=Depends(get_db)):
    return alert_service.create_investigation(
        db, body.alert_id, created_by=user["username"], assigned_to=body.assigned_to, notes=body.notes)


@router.patch("/{investigation_id}", summary="Update status, decision, notes or assignee")
def update_investigation(investigation_id: int, body: InvestigationUpdate,
                         user: dict = Depends(ANALYST_OR_ADMIN), db=Depends(get_db)):
    return alert_service.update_investigation(
        db, investigation_id, status=body.status, decision=body.decision, notes=body.notes,
        assigned_to=body.assigned_to)
