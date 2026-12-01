# Power BI dashboards

Power BI is the management-reporting layer. It reads only from the reporting views in
`database/views.sql` (created automatically on PostgreSQL), never from the raw tables.

> **Status:** the views are tested (they run as valid SQL, see `tests/test_database.py`). The `.pbix`
> report itself is **not included** and `measures.dax` has **not been opened in Power BI Desktop** —
> I can't run Power BI where this project was built. Follow the steps below; it is about an hour of work.

## 1. Connect

1. Power BI Desktop → **Get data → PostgreSQL database**.
2. Server: your database host (for Neon, the host from the connection string, e.g. `ep-xxxx.region.aws.neon.tech`).
   Database: its name. Data connectivity mode: **Import**.
3. Neon requires SSL; if Desktop reports an SSL error, install the Npgsql provider it points to, or
   tick *Validate server certificate* off only for a local test.
4. Select these views: `v_transactions_enriched`, `v_daily_summary`, `v_hourly_pattern`,
   `v_geo_risk`, `v_high_risk_customers`, `v_alert_queue`.
5. Local Docker database: server `localhost:5432`, database `finsight`, user/password `finsight`.

The views only exist on PostgreSQL. If you run in SQLite demo mode, use Docker Postgres or Neon for Power BI.

## 2. Model

- Add a Calendar table and the `txn_date` column described at the top of `measures.dax`.
- Fact table: `v_transactions_enriched`. The other views are pre-aggregated and need no relationships.
- Paste `measures.dax` into a new Measures table.

## 3. Pages

| Page | Question | Visuals (source) |
| --- | --- | --- |
| 1. Transaction overview | How much moves, and through which channels? | Cards: Total Transactions, Total Value, Fraud Rate, Open Alerts · donut by `type` · column by `channel` · line of `v_daily_summary[txn_count]` by `day_index` |
| 2. Fraud detection analytics | Is the detection working? | Cards: High Risk Precision, Fraud Recall, Fraud Value Caught % · column of transactions by `risk_band` · histogram of `risk_score` · table of `v_alert_queue` sorted by `risk_score` |
| 3. High-risk customers | Who needs attention first? | Table `v_high_risk_customers` (top 20 by `max_risk_score`) · scatter `alert_count` vs `max_risk_score` coloured by `risk_segment` · slicer on `country_code` · drill-through to a customer page filtered on `customer_id` |
| 4. Geographic risk | Where is fraud concentrated? | Filled map of `v_geo_risk[fraud_count]` by `country_name` · bar of fraud rate by `country_risk_tier` · foreign-IP share card |
| 5. Trends | When does fraud happen, and is it rising? | Line: Fraud Rate 7D by Date · matrix `hour_of_day` × weekday heat-map from `v_hourly_pattern` · fraud value by day (`v_daily_summary[fraud_amount]`) |

## 4. Design rules

- One slicer panel (date, type, channel, country, risk band), synced across pages.
- Colour: red only for risk (use CRITICAL = dark red, HIGH = orange, MEDIUM = amber, LOW = green consistently).
- Add a tooltip page showing a transaction's `risk_score`, band and probability.
- Say on the report that data is **simulated** if you use the synthetic generator.

## 5. Publish (optional)

Publishing to the Power BI Service needs a Microsoft work/school account. For a college demo, export each page to PDF
and include screenshots in your report.
