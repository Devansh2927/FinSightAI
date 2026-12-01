-- FinSight AI schema. Portable between PostgreSQL (production) and SQLite (local demo / tests).
-- Placeholders replaced by backend/database/init_db.py:
--   {{AUTO_PK}}              -> BIGSERIAL PRIMARY KEY  (PostgreSQL) | INTEGER PRIMARY KEY AUTOINCREMENT (SQLite)
--   {{TXN_FEATURE_COLUMNS}}  -> one DOUBLE PRECISION column per model feature (src/features/feature_spec.py)

CREATE TABLE IF NOT EXISTS country_ref (
    country_code VARCHAR(2) PRIMARY KEY,
    country_name TEXT NOT NULL,
    risk_tier    SMALLINT NOT NULL            -- 1 low, 2 medium, 3 high
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id  VARCHAR(20) PRIMARY KEY,
    full_name    TEXT,
    country_code VARCHAR(2),
    kyc_level    SMALLINT NOT NULL DEFAULT 1,
    risk_segment VARCHAR(10),
    onboarded_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS merchants (
    merchant_id        VARCHAR(20) PRIMARY KEY,
    merchant_name      TEXT,
    mcc                VARCHAR(4),
    country_code       VARCHAR(2),
    merchant_risk_tier SMALLINT NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS devices (
    device_id     VARCHAR(40) PRIMARY KEY,
    os            TEXT,
    first_seen_at TIMESTAMP
);

-- Devices a customer registered (trusted). A transaction from any other device is "new".
CREATE TABLE IF NOT EXISTS customer_devices (
    customer_id   VARCHAR(20) NOT NULL REFERENCES customers(customer_id),
    device_id     VARCHAR(40) NOT NULL REFERENCES devices(device_id),
    registered_at TIMESTAMP,
    PRIMARY KEY (customer_id, device_id)
);

CREATE TABLE IF NOT EXISTS transactions (
    txn_id           BIGINT PRIMARY KEY,
    step             INTEGER NOT NULL,               -- hour index, 0..742 (PaySim)
    txn_ts           TIMESTAMP NOT NULL,
    type             VARCHAR(12) NOT NULL,           -- TRANSFER, CASH_OUT, PAYMENT, CASH_IN, DEBIT
    amount           DOUBLE PRECISION NOT NULL,
    name_orig        VARCHAR(20) NOT NULL REFERENCES customers(customer_id),
    old_balance_org  DOUBLE PRECISION,
    new_balance_org  DOUBLE PRECISION,
    name_dest        VARCHAR(20) NOT NULL,           -- customer (C...) or merchant (M...)
    old_balance_dest DOUBLE PRECISION,
    new_balance_dest DOUBLE PRECISION,
    channel          VARCHAR(10),
    device_id        VARCHAR(40),
    ip_country       VARCHAR(2),
    is_fraud         SMALLINT NOT NULL DEFAULT 0,    -- ground-truth label, used for training and evaluation only
    is_flagged_fraud SMALLINT NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_txn_orig_step ON transactions(name_orig, step);
CREATE INDEX IF NOT EXISTS ix_txn_step ON transactions(step);
CREATE INDEX IF NOT EXISTS ix_txn_type ON transactions(type);
CREATE INDEX IF NOT EXISTS ix_txn_fraud ON transactions(is_fraud);

CREATE TABLE IF NOT EXISTS txn_features (
    txn_id BIGINT PRIMARY KEY REFERENCES transactions(txn_id),
    {{TXN_FEATURE_COLUMNS}}
);

CREATE TABLE IF NOT EXISTS risk_scores (
    txn_id            BIGINT PRIMARY KEY REFERENCES transactions(txn_id),
    fraud_probability DOUBLE PRECISION NOT NULL,
    anomaly_score     DOUBLE PRECISION NOT NULL,
    rule_score        DOUBLE PRECISION NOT NULL,
    risk_score        DOUBLE PRECISION NOT NULL,     -- 0..100
    risk_band         VARCHAR(10) NOT NULL,          -- LOW, MEDIUM, HIGH, CRITICAL
    cluster_id        SMALLINT,
    scored_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_risk_band ON risk_scores(risk_band);
CREATE INDEX IF NOT EXISTS ix_risk_score ON risk_scores(risk_score);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id     {{AUTO_PK}},
    txn_id       BIGINT NOT NULL UNIQUE REFERENCES transactions(txn_id),
    risk_score   DOUBLE PRECISION NOT NULL,
    risk_band    VARCHAR(10) NOT NULL,
    reason_codes TEXT,                               -- pipe-separated, e.g. RULE:ACCOUNT_DRAIN|MODEL:...
    status       VARCHAR(24) NOT NULL DEFAULT 'OPEN',  -- OPEN, UNDER_INVESTIGATION, CLOSED_FRAUD, CLOSED_FALSE_POSITIVE
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_alert_status ON alerts(status);
CREATE INDEX IF NOT EXISTS ix_alert_band ON alerts(risk_band);

CREATE TABLE IF NOT EXISTS investigations (
    investigation_id {{AUTO_PK}},
    alert_id    BIGINT NOT NULL REFERENCES alerts(alert_id),
    assigned_to VARCHAR(50),
    status      VARCHAR(20) NOT NULL DEFAULT 'OPEN',   -- OPEN, IN_PROGRESS, ESCALATED, CLOSED
    decision    VARCHAR(20),                           -- CONFIRMED_FRAUD, FALSE_POSITIVE, ESCALATED
    notes       TEXT,
    created_by  VARCHAR(50),
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_inv_alert ON investigations(alert_id);

CREATE TABLE IF NOT EXISTS users (
    user_id       {{AUTO_PK}},
    username      VARCHAR(50) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          VARCHAR(20) NOT NULL,                -- admin, analyst, viewer
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
