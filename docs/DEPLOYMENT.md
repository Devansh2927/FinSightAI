# Deployment guide

Two routes: **A.** the whole stack on your machine with Docker, **B.** free cloud hosting with Neon (database) and
Render (one web service: API + web console). Do A first; it proves the containers work before you involve a cloud.

> **Not yet run end to end.** The Dockerfiles, `docker-compose.yml`, `render.yaml` and CI workflow were written and
> syntax-checked, but the project was built in an environment without Docker, PostgreSQL or internet access to those
> services. Expect to fix small things on first run, and use the troubleshooting list at the bottom.

## A. Docker on your machine

```powershell
copy .env.example .env          # optional for compose; it sets its own development values
docker compose up --build -d
docker compose --profile tools run --rm pipeline     # loads 200,000 PaySim-style transactions, scores them
```

Open http://localhost:8000 (login `analyst` / `analyst123!`); API docs at http://localhost:8000/docs.
These demo logins exist only when `ENVIRONMENT=development`.

Stop with `docker compose down` (add `-v` to delete the database volume).

## B. Neon + Render (free tiers)

Limits below were read from the providers' official pages on 2026-11-13. Plans change; confirm before relying on them.

| Service | Free tier facts that matter here |
| --- | --- |
| Render web service | Spins down after 15 minutes without traffic; about one minute to wake; 750 free instance hours per workspace per month |
| Render Postgres (free) | **Expires 30 days after creation**, so use Neon instead |
| Neon | 1 GB storage per project; 100 compute-hours per month; compute suspends after 5 minutes idle |

For scale: 40,000 transactions take about 16 MB in SQLite, so 150,000 should fit comfortably inside 1 GB on Neon
(PostgreSQL overhead is larger; this is an estimate, not a measurement).
The free instance's RAM was not stated on the page I read. The model plus pandas and scikit-learn used about 183 MB when
measured; the web framework adds to that. Watch the Render logs on the first deploy.

### 1. Put the code on GitHub

```powershell
git init
git add .
git commit -m "FinSight AI"
git branch -M main
git remote add origin https://github.com/<you>/FinSight-AI.git
git push -u origin main
```

### 2. Create the Neon database

Create a project, then copy the **connection string** (it looks like
`postgresql://user:pass@ep-xxxx.region.aws.neon.tech/dbname?sslmode=require`). The app accepts it as is.
Treat it as a password.

### 3. Load data and train — from your laptop

```powershell
python -m src.pipeline --rows 150000 --db "<your Neon connection string>" --reset
```

This creates the tables and reporting views, loads and scores the data, and writes `models/fraud_model.joblib`.
It can take several minutes over the internet. To use real PaySim instead:
`--csv data\raw\<file>.csv --sample 150000` (keeps every fraud row, so the fraud share rises — say so in your report).

### 4. Commit the model and pin versions

The API serves `models/fraud_model.joblib`. A scikit-learn model must be loaded with the version that saved it:

```powershell
pip freeze | findstr /i "scikit-learn xgboost numpy pandas"
```

Edit `requirements-backend.txt` so those four lines use `==` with your versions, then:

```powershell
git add models/fraud_model.joblib requirements-backend.txt
git commit -m "Ship trained model and pin versions"
git push
```

If you skip this, Render trains a default model on synthetic data during the build. The app still works, but live
predictions would then use a different model from the one that scored the stored data.

### 5. Deploy on Render

Dashboard → **New → Blueprint** → select the repo (it reads `render.yaml`). It creates **one** web service,
`finsight`, that serves both the API and the web console, so there are no URLs to cross-wire and no CORS setup.
Fill the variables marked as secret:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Neon connection string |
| `ADMIN_PASSWORD` | a strong password (also set `ANALYST_PASSWORD`, `VIEWER_PASSWORD` if wanted) |

`SECRET_KEY` is generated for you.

### 6. Check it works

1. `https://<app>.onrender.com/api/v1/health` shows `"status": "healthy"`, `"database": true`, `"model_loaded": true`.
2. Open `https://<app>.onrender.com`, sign in with the admin account, and walk through the six pages.
3. `https://<app>.onrender.com/docs` has the interactive API documentation.

The first request after idle takes about a minute (Render wake-up, then Neon wake-up); the console shows a notice while
it waits. To avoid this during a live demo, open the site a few minutes before presenting.

## Production hardening checklist

Fine for a college demo as configured; for real customer data you would also need:

- [ ] Strong, unique secrets in a secret manager; no demo accounts
- [ ] A database user with only the privileges the API needs; backups and point-in-time recovery
- [ ] Rate limiting and account lockout on `/auth/login`; token revocation
- [ ] Audit logging of who viewed or changed what; log shipping and alerting
- [ ] Data-protection review (customer data, retention, access control, regional rules)
- [ ] Scheduled retraining, drift monitoring and a model registry with approval before promotion
- [ ] Load testing; more than one API instance behind a health-checked load balancer

## Troubleshooting

| Symptom | Likely cause and fix |
| --- | --- |
| Health says `degraded`, `model_loaded: false` | `models/fraud_model.joblib` missing or trained with a different scikit-learn. Re-run step 4 |
| `503 Model file not found` on `/predict` | Same as above |
| API refuses to start: `SECRET_KEY must be set` | `ENVIRONMENT=production` needs `SECRET_KEY` (32+ chars) and `ADMIN_PASSWORD` |
| Console shows "Cannot reach the API" | The service is still waking up — wait a minute and retry |
| Blank page or 404 on `/` | `frontend_web/` was not deployed; check it is committed and not git-ignored |
| `sslmode` or SSL errors to Neon | Use the connection string exactly as Neon gives it, with `?sslmode=require` |
| `Database already holds N transactions` | Add `--reset` to replace the data |
| Pipeline very slow against Neon | Lower `--rows`, or run the pipeline against local Docker Postgres and use `pg_dump` / `pg_restore` to Neon |
| Model warns about version mismatch | Pin versions as in step 4 and retrain |

## Updating a deployed system

- **Code change:** push to `main`; Render rebuilds.
- **New data or retrained model:** repeat steps 3 and 4.
- **Rotate secrets:** change the variable in Render and redeploy; existing tokens become invalid.
