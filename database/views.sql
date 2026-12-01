-- Reporting views for Power BI. PostgreSQL syntax (CREATE OR REPLACE VIEW).
-- Applied automatically on PostgreSQL by backend/database/init_db.py.
-- Power BI should read only from these views, never from the raw tables.

CREATE OR REPLACE VIEW v_transactions_enriched AS
SELECT t.txn_id, t.step, t.txn_ts, t.type, t.amount, t.name_orig AS customer_id, t.name_dest,
       t.channel, t.ip_country, t.device_id, t.is_fraud,
       c.country_code AS customer_country, c.risk_segment, c.kyc_level,
       r.fraud_probability, r.anomaly_score, r.rule_score, r.risk_score,
       COALESCE(r.risk_band, 'LOW') AS risk_band, r.cluster_id,
       a.alert_id, a.status AS alert_status
FROM transactions t
JOIN customers c ON c.customer_id = t.name_orig
LEFT JOIN risk_scores r ON r.txn_id = t.txn_id
LEFT JOIN alerts a ON a.txn_id = t.txn_id;

CREATE OR REPLACE VIEW v_daily_summary AS
SELECT step / 24 AS day_index,
       COUNT(*) AS txn_count,
       SUM(amount) AS total_amount,
       SUM(is_fraud) AS fraud_count,
       SUM(CASE WHEN is_fraud = 1 THEN amount ELSE 0 END) AS fraud_amount
FROM transactions
GROUP BY step / 24;

CREATE OR REPLACE VIEW v_hourly_pattern AS
SELECT step % 24 AS hour_of_day, type,
       COUNT(*) AS txn_count, SUM(is_fraud) AS fraud_count
FROM transactions
GROUP BY step % 24, type;

CREATE OR REPLACE VIEW v_geo_risk AS
SELECT t.ip_country, COALESCE(cr.country_name, t.ip_country) AS country_name,
       COALESCE(cr.risk_tier, 1) AS country_risk_tier,
       COUNT(*) AS txn_count, SUM(t.amount) AS total_amount, SUM(t.is_fraud) AS fraud_count
FROM transactions t
LEFT JOIN country_ref cr ON cr.country_code = t.ip_country
WHERE t.ip_country IS NOT NULL
GROUP BY t.ip_country, cr.country_name, cr.risk_tier;

CREATE OR REPLACE VIEW v_high_risk_customers AS
SELECT t.name_orig AS customer_id, c.country_code, c.risk_segment,
       MAX(r.risk_score) AS max_risk_score,
       COUNT(a.alert_id) AS alert_count,
       SUM(CASE WHEN r.risk_band IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END) AS high_risk_txns
FROM risk_scores r
JOIN transactions t ON t.txn_id = r.txn_id
JOIN customers c ON c.customer_id = t.name_orig
LEFT JOIN alerts a ON a.txn_id = r.txn_id
WHERE r.risk_band <> 'LOW'
GROUP BY t.name_orig, c.country_code, c.risk_segment;

CREATE OR REPLACE VIEW v_alert_queue AS
SELECT a.alert_id, a.txn_id, a.risk_score, a.risk_band, a.status, a.reason_codes, a.created_at,
       t.type, t.amount, t.name_orig AS customer_id, t.step,
       i.investigation_id, i.assigned_to, i.decision
FROM alerts a
JOIN transactions t ON t.txn_id = a.txn_id
LEFT JOIN investigations i ON i.alert_id = a.alert_id;
