<p align="center"><img src="frontend_web/assets/logo.svg" width="84" alt="FinSight AI logo"></p>
<h1 align="center">FinSight AI</h1>
<p align="center"><b>Financial Fraud &amp; Transaction Intelligence Platform</b><br>
Machine-learning risk scoring · explainable alerts · investigation workflow · analytics dashboard</p>

![Dashboard](docs/screenshots/dashboard.png)

| Live fraud check | Investigation board |
| --- | --- |
| ![Live check](docs/screenshots/live-check.png) | ![Alerts](docs/screenshots/alerts-board.png) |

| Transaction explanation | Model performance |
| --- | --- |
| ![Transaction](docs/screenshots/transaction-detail.png) | ![Model](docs/screenshots/model.png) |

More: [login](docs/screenshots/login.png) · [light theme](docs/screenshots/dashboard-light.png)

An end-to-end fraud analytics product: a transaction warehouse, a feature and machine-learning engine, an explainable
risk score, an alert and investigation workflow, a REST API, a web console, and Power BI reporting views — with
Docker and cloud deployment files.

| Part | What it does |
| --- | --- |
| **Data** | PaySim loader and generators (a 3.5M-row PaySim-style set, and a richer one with devices / IP countries) |
| **Features** | Balance-drain, balance-mismatch, velocity, personal baseline, new-device / beneficiary / IP; no look-ahead |
| **Models** | Random Forest + boosted trees (supervised), Isolation Forest (anomaly), K-Means (behaviour clusters) |
| **Risk engine** | Blends model, anomaly and rules into a 0–100 score, four bands, and reason codes per alert |
| **API** | FastAPI: JWT auth with roles, transactions, live scoring, alerts, investigations, analytics, model metrics |
| **Web console** | Single-page app (no build step): dashboard, transaction explorer, live what-if scoring, drag-and-drop alert board, customer profiles, model page; dark / light theme, responsive |
| **BI** | PostgreSQL reporting views + Power BI guide and DAX measures |
| **Deploy** | Docker Compose, Render blueprint (one service), GitHub Actions CI |

Architecture, scoring formula, security model and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start (about 5 minutes, no database install)

Windows PowerShell shown; use `python3` and `source .venv/bin/activate` on macOS/Linux. Python 3.11 recommended.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                                    # run the tests first

copy .env.example .env
python -m src.pipeline --paysim-like --rows 150000 --fraud-rate 0.004 --reset --skip-train
uvicorn backend.main:app --reload                      # API + web console -> http://127.0.0.1:8000
```

Open **http://127.0.0.1:8000** and sign in with a demo account (development mode only):
`admin` / `admin123!`, `analyst` / `analyst123!`, `viewer` / `viewer123!` (viewer is read-only).
API docs are at `/docs`. `--skip-train` uses the trained model in `models/`; to rebuild it for your Python/scikit-learn
version: `python -m src.ml.train_paysim --rows 3500000` (a few minutes), then run the pipeline line again.

Things to try: click a scenario in **Live Check**; open a row in **Transactions**; drag a card across the **Alerts**
board; press `/` to search a customer ID; toggle the theme.

## Large-scale training (3.5 million rows)

```powershell
python -m src.ml.train_paysim --rows 3500000 --real-sample data\raw\real_paysim_sample.csv
```
Generates PaySim-shaped data, trains with a time-based split, and saves `models/fraud_model.joblib` and
`models/metrics.json`. Held-out PR-AUC 0.925; details and caveats in [docs/SYNTHETIC_DATA.md](docs/SYNTHETIC_DATA.md).

## Using the real PaySim dataset

1. Download it from Kaggle (search "Synthetic Financial Datasets For Fraud Detection"), put the CSV in `data\raw\`.
2. `python -m src.pipeline --csv data\raw\<file>.csv --sample 200000 --reset`

`--sample` keeps **all** fraud rows plus enough legitimate rows to reach the total, which raises the fraud share; state
that in your report. Real PaySim has almost one transaction per sender, so history features add little there
(details in [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)). The synthetic generator exists for that reason.

## Using PostgreSQL

Set `DATABASE_URL=postgresql://user:pass@host:5432/dbname` in `.env` (or pass `--db` to the pipeline). Tables and the
Power BI views are created automatically. `docker compose up` gives you PostgreSQL, the API and the dashboard together.

## API overview

Interactive docs at `/docs`. Log in with `POST /api/v1/auth/login`, then use **Authorize**.

| Endpoint | Method | Role | Purpose |
| --- | --- | --- | --- |
| `/api/v1/health` | GET | public | Database and model status |
| `/api/v1/auth/login` | POST | public | Get a token |
| `/api/v1/transactions` | GET | any | Filter, sort, page transactions |
| `/api/v1/transactions/{id}` | GET | any | Detail with score, alert, reason codes, features |
| `/api/v1/predict` | POST | analyst, admin | Score one transaction live |
| `/api/v1/fraud-alerts` | GET | any | Alert queue, highest risk first |
| `/api/v1/customers` | GET | any | Search customers |
| `/api/v1/customers/{id}/risk` | GET | any | Customer risk profile |
| `/api/v1/investigations` | GET / POST | any / analyst, admin | List / open a case on an alert |
| `/api/v1/investigations/{id}` | PATCH | analyst, admin | Status, decision, notes |
| `/api/v1/analytics/*` | GET | any | overview, trends, hourly, by-type, risk-bands, geo, top-risk-customers |
| `/api/v1/model/metrics` | GET | any | Held-out model performance |

Try `POST /api/v1/predict` with:

```json
{"type": "TRANSFER", "amount": 182000, "old_balance_org": 190000,
 "is_new_device": true, "is_foreign_ip": true, "is_new_beneficiary": true, "amount_zscore": 6.0}
```

## How scoring works

`risk = 100 × (0.60·P_fraud + 0.25·S_anomaly + 0.15·R_rules)`, banded LOW < 30 ≤ MEDIUM < 55 ≤ HIGH < 80 ≤ CRITICAL.
Every alert stores its reasons: fired rules (e.g. `RULE:ACCOUNT_DRAIN`) and the features that are far from normal.
Models are trained on the first 70% of the timeline, calibrated on the next 15%, and evaluated on the final 15%,
against a rules-only baseline.

> **About the numbers.** On the synthetic data the held-out metrics are good (one 120,000-row run: PR-AUC about 0.88,
> precision about 0.90, recall about 0.78, against about 0.2 PR-AUC for rules alone). That shows the pipeline works. It
> does **not** show real-world accuracy, because the fraud patterns are simulated. Dashboard precision/recall figures
> include the training period and are optimistic; `/api/v1/model/metrics` is the honest one.

## Project layout

```
frontend_web/ Web console (HTML/CSS/JS, served by FastAPI): index.html, css/, js/ (one module per page), assets/logo.svg
backend/    FastAPI app: api/ (routes), services/ (logic), database/, core/ (config, security), schemas/
frontend/   Original Streamlit dashboard (optional, legacy): streamlit run frontend/main.py
src/        ingestion/ (data), features/, detection/ (rules, risk), ml/ (training), pipeline.py
database/   schema.sql, views.sql (Power BI)
powerbi/    setup guide + DAX measures
tests/      pytest suite
docs/       ARCHITECTURE.md, DEPLOYMENT.md, DATA_DICTIONARY.md
```

`src/preprocessing/` is an empty placeholder — preprocessing lives in `src/features`.

## Deployment

Docker Compose and a free Neon + Render route (one web service: API and UI together) are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## What has and hasn't been verified

Built and checked in a sandbox that had Python, pandas and scikit-learn but **no FastAPI, Streamlit, PostgreSQL, XGBoost,
Docker or internet access to hosting services**. Be clear with yourself and your examiner about which is which.

| Verified by running | Checked only with stand-ins | Not run at all |
| --- | --- | --- |
| Data generator, feature builder (against brute force, leakage test), training, calibration, risk engine, rules | API route logic, executed with a small stand-in for FastAPI against the real services and database. The **web console was exercised in a real Chromium browser** (every page, login, drawers, live scoring, drag-and-drop workflow, light theme, phone width) against that stand-in | A real FastAPI server serving the UI (`StaticFiles` mount) and the HTTP tests (`tests/test_api.py` is skipped without FastAPI); Streamlit rendering |
| Full pipeline on SQLite; every SQL query and `views.sql`; batch-vs-live feature parity | | PostgreSQL path (SQLAlchemy/psycopg), XGBoost path, `docker build`, `docker compose`, Render and Neon deployment, Power BI report and DAX |
| Auth, password hashing, roles, investigation workflow (39 tests pass) | | |

So the first thing to do is `pip install -r requirements.txt` and `python -m pytest -q` in your own environment; the
HTTP tests then run for the first time. CI (`.github/workflows/ci.yml`) runs the same on every push.

## Roadmap ideas

Real-time streaming ingestion; SHAP explanations in the dashboard; scheduled retraining with drift monitoring; graph
features (shared devices and beneficiaries) to expose fraud rings; an AML extension; rate limiting and audit logging.
