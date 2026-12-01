"""FinSight AI - Financial Fraud & Transaction Intelligence API.

Run locally:   uvicorn backend.main:app --reload
Interactive docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api import alerts, analytics, auth, customers, investigations, predictions, transactions
from backend.core.config import get_settings
from backend.core.errors import AppError
from backend.database.connection import get_database
from backend.database.init_db import init_db, seed_users
from backend.services import fraud_service

API_PREFIX = "/api/v1"
VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()          # fails fast on unsafe production configuration
    db = get_database()
    init_db(db)
    seed_users(db, settings)
    yield


app = FastAPI(
    title="FinSight AI",
    description=(
        "Financial Fraud & Transaction Intelligence Platform.\n\n"
        "Scores transactions with machine learning, explains the result, raises alerts and "
        "tracks investigations. Use **Authorize** with a token from `POST /api/v1/auth/login`."
    ),
    version=VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


for router in (auth.router, transactions.router, predictions.router, customers.router,
               alerts.router, investigations.router, analytics.router):
    app.include_router(router, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}/health", tags=["System"])
def health():
    """Liveness + readiness: database reachable, model file present."""
    try:
        get_database().fetch_one("SELECT 1 AS ok")
        db_ok = True
    except Exception:
        db_ok = False
    try:
        fraud_service.get_artifact()
        model_ok = True
    except Exception:
        model_ok = False
    return {"status": "healthy" if db_ok and model_ok else "degraded", "database": db_ok,
            "model_loaded": model_ok, "version": VERSION}


# ---- Web UI -------------------------------------------------------------------------------
# The single-page app in frontend_web/ is served by this same process (same origin, so no CORS
# set-up and one service to deploy). Mounted last so /api/v1/* and /docs keep priority.
WEB_DIR = Path(os.getenv("WEB_DIR") or Path(__file__).resolve().parent.parent / "frontend_web")
if (WEB_DIR / "index.html").exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
else:
    @app.get("/", tags=["System"], include_in_schema=False)
    def home():
        return {"application": "FinSight AI", "status": "running", "version": VERSION, "docs": "/docs"}
