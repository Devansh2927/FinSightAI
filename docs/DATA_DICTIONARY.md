# Data dictionary

## Source: PaySim (Kaggle, "Synthetic Financial Datasets For Fraud Detection")

Mobile-money transactions simulated from real logs, 743 hourly steps (about 30 days). Verify the
row count and fraud count in your own notebook before quoting them.

| PaySim column | Platform column | Meaning |
| --- | --- | --- |
| `step` | `step` | Hour index, 0–742 |
| `type` | `type` | TRANSFER, CASH_OUT, PAYMENT, CASH_IN, DEBIT |
| `amount` | `amount` | Transaction amount in local currency |
| `nameOrig` | `name_orig` | Sender (`C…` customer) |
| `oldbalanceOrg` / `newbalanceOrig` | `old_balance_org` / `new_balance_org` | Sender balance before / after |
| `nameDest` | `name_dest` | Receiver (`C…` customer or `M…` merchant) |
| `oldbalanceDest` / `newbalanceDest` | `old_balance_dest` / `new_balance_dest` | Receiver balance before / after (0 for merchants) |
| `isFraud` | `is_fraud` | Ground-truth label |
| `isFlaggedFraud` | `is_flagged_fraud` | PaySim's own rule: transfer above 200,000 |

Added by the platform: `txn_id`, `txn_ts` (start date + step), `channel`, and — **synthetic generator only** —
`device_id` and `ip_country`.

> **Important property of real PaySim:** almost every sender (`nameOrig`) appears only once. Customer-history
> features (velocity, personal baseline, new beneficiary) therefore carry little signal on the real file. The synthetic
> generator creates repeat customers so those features can be demonstrated. Check `df.nameOrig.nunique()` in your
> notebook and discuss this in your report.

## Database tables

| Table | Purpose |
| --- | --- |
| `country_ref` | Country code, name, risk tier (1 low – 3 high) |
| `customers` | Customer master (country, KYC level, segment) |
| `merchants` | Merchant master (MCC, country, risk tier) |
| `devices`, `customer_devices` | All devices seen; devices each customer has registered (trusted) |
| `transactions` | Every transaction, with the fraud label |
| `txn_features` | One row of model features per transaction (columns below) |
| `risk_scores` | Fraud probability, anomaly score, rule score, 0–100 risk score, band, cluster |
| `alerts` | One per transaction scoring 30 or more; reason codes and workflow status |
| `investigations` | Analyst cases on alerts: assignee, status, decision, notes |
| `users` | Login accounts with salted PBKDF2 password hashes and a role |

Differences from the earlier blueprint: tables live in one schema (no `core.` / `mon.` prefixes) so the same SQL runs on
SQLite and PostgreSQL, and there is no separate `accounts` table because in PaySim a customer is the account.

## Model features (`txn_features`)

| Feature | Definition |
| --- | --- |
| `amount_log` | log(1 + amount) |
| `type_*` | One-hot transaction type |
| `balance_drain_ratio` | amount / sender balance before (0 for CASH_IN, capped at 5) |
| `orig_balance_error`, `dest_balance_error` | Signed log of (expected − recorded) balance; non-zero means books don't add up |
| `orig_zero_after` | Sender left with zero balance |
| `dest_old_zero` | Receiver account was empty (customers only) |
| `is_dest_merchant` | Receiver id starts with `M` |
| `hour_of_day`, `is_night` | `step` mod 24; hours 0–5 |
| `prior_txn_count` | Earlier transactions by this sender |
| `txn_count_1h` | Earlier transactions by this sender in the same hourly step |
| `txn_count_24h`, `amount_sum_24h_log` | Earlier transactions / value in the last 24 steps |
| `hours_since_prev` | Hours since the sender's previous transaction (744 if none) |
| `amount_zscore` | (amount − sender's past mean) / past std, needs 3+ past transactions, clipped ±10 |
| `is_new_beneficiary` | First payment from this sender to this receiver |
| `is_new_device` | Device not in the sender's registered devices |
| `is_foreign_ip` | IP country differs from the customer's home country |

All history features use only earlier transactions (by `step`, then `txn_id`). A test (`test_no_future_leakage`)
guards this.

## Reason codes (`alerts.reason_codes`)

Pipe-separated. `RULE:<CODE>` = a fired rule (see `src/detection/rules.py`); `MODEL:<text>` = a feature far from the
legitimate norm that the model relies on.
