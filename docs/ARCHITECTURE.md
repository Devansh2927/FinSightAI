# Architecture

```mermaid
flowchart LR
    A[PaySim CSV<br/>or synthetic generator] --> B[ETL<br/>src/ingestion]
    B --> C[(PostgreSQL / SQLite<br/>customers, transactions,<br/>features, scores, alerts)]
    C --> D[Feature engineering<br/>src/features]
    D --> E[Models<br/>RF + boosted trees<br/>Isolation Forest, K-Means]
    E --> F[Risk engine<br/>src/detection]
    F --> C
    C --> G[FastAPI backend<br/>REST + JWT]
    E --> G
    G --> H[Web console<br/>frontend_web]
    C --> I[Reporting views] --> J[Power BI]
```

Two programs share one database:

- **Pipeline** (`python -m src.pipeline`) — batch job. Loads data, builds features, trains, scores every
  transaction, writes `risk_scores` and `alerts`.
- **API + dashboard** — read the database; score single transactions live; record investigations.

## Layers

| Layer | Code | Responsibility |
| --- | --- | --- |
| Data | `src/ingestion` | PaySim reader, synthetic generator, loader, reference data |
| Features | `src/features` | History + row features; one definition used in batch and live |
| Detection | `src/detection` | Rules, risk score blending, bands, reason codes |
| ML | `src/ml` | Time-based training, calibration, evaluation, model artifact |
| Database | `backend/database`, `database/*.sql` | Schema, SQLite and PostgreSQL access, views |
| Services | `backend/services` | Business logic; no web framework imports, so it is unit-tested directly |
| API | `backend/api`, `backend/main.py` | HTTP routes, auth, validation, error mapping |
| Web console | `frontend_web` | Static single-page app (HTML/CSS/JS, SVG charts, no build step) served by the API; calls `/api/v1`. The older Streamlit app in `frontend/` is optional |

## Risk score

```
risk = 100 × (0.60 · P_fraud + 0.25 · S_anomaly + 0.15 · R_rules)
```

| Band | Score | Intended action |
| --- | --- | --- |
| LOW | below 30 | No alert |
| MEDIUM | 30 to under 55 | Alert, batch review |
| HIGH | 55 to under 80 | Investigator queue |
| CRITICAL | 80 and above | Immediate review |

`P_fraud` is the average of Random Forest and boosted trees, calibrated with isotonic regression on the validation
period. `S_anomaly` is the Isolation Forest score rescaled with the training distribution. `R_rules` is the sum of fired
rule weights, capped at 1. Weights and cut-offs are in `src/detection/risk_engine.py`; tune them on a validation period so
HIGH + CRITICAL volume matches your analysts' capacity.

## Training protocol

1. Split by time on `step`: first 70% train, next 15% validation, last 15% test. Never random.
2. Imbalance handled inside the training fold only (class weights, `scale_pos_weight` capped at 50).
3. Calibrate on validation; pick the F1-optimal threshold on validation.
4. Report metrics on the test period only: PR-AUC (headline), ROC-AUC, precision / recall / F1 at the threshold,
   confusion matrix, precision and recall at top-K, share of fraud value caught, alerts per true fraud.
5. Compare against a **rules-only baseline** so the value of ML is measured, not assumed.

XGBoost is used when installed (it is in `requirements-backend.txt`); otherwise scikit-learn's
HistGradientBoosting is the fallback, which is what the sandbox tests used.

## Live scoring

`POST /api/v1/predict` builds the same features as the batch job. History comes from one SQL query on the sender's
earlier transactions (`fraud_service.fetch_history`), and a test (`test_batch_and_online_features_agree`) proves the two
paths produce identical features. If no sender id is given, history features default to "no history" and the caller may
pass what-if context.

## Security model

- JWT bearer tokens (HS256, 8-hour default), PBKDF2-SHA256 password hashes with per-user salt.
- Roles: `viewer` (read), `analyst` (read, score, open and update investigations), `admin` (same as analyst).
- Production start-up refuses to run without a 32+ character `SECRET_KEY` and an `ADMIN_PASSWORD`.
- CORS restricted to `ALLOWED_ORIGINS`; only GET, POST, PATCH allowed.
- All SQL uses bound parameters; sort columns are whitelisted.

Not included: rate limiting, account lockout, audit log of reads, token revocation, field-level encryption.

## Design decisions

- **One portable SQL dialect.** Named `:params`, integer flags, no schemas, so the same queries run on SQLite (zero-setup
  demo, tests) and PostgreSQL (Docker, Neon). `database/views.sql` is PostgreSQL-only and is checked on SQLite in tests.
- **Services without the web framework.** Business logic is testable without FastAPI installed.
- **Reason codes stored with each alert.** An investigator sees *why* an alert exists (fired rules plus the features that
  are far from normal), not only a number.
- **Synthetic generator beside real PaySim.** Real PaySim has almost one transaction per sender, so history features have
  little to work on. The generator provides repeat customers, devices and IP countries.

## Known limitations

- Scores for the training period are in-sample; dashboard precision and recall on them are optimistic. Use
  `/model/metrics` (held-out period) for honest numbers.
- Synthetic fraud patterns are simplified. Metrics on them show the pipeline works, not real-world accuracy.
- Batch scoring only; the API scores one transaction at a time and does not persist what-if predictions.
- Single model version, no model registry, no drift monitoring or scheduled retraining.
- Explanations are a lightweight stand-in for SHAP at serving time; SHAP itself is installed for offline analysis.
