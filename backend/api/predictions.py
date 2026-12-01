from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.api.deps import ANALYST_OR_ADMIN, get_current_user, get_db
from backend.schemas.prediction import PredictRequest, PredictResponse
from backend.services import fraud_service

router = APIRouter(tags=["Fraud prediction"])


@router.post("/predict", response_model=PredictResponse, summary="Score one transaction",
             dependencies=[Depends(ANALYST_OR_ADMIN)])
def predict(request: PredictRequest, db=Depends(get_db)):
    """Returns the calibrated fraud probability, anomaly score, rule score, the blended
    0-100 risk score, its band, and the reasons behind it."""
    return fraud_service.predict(db, request.model_dump())


@router.get("/model/metrics", summary="Held-out performance of the deployed model",
            dependencies=[Depends(get_current_user)])
def model_metrics():
    return fraud_service.model_metrics()
