# Synthetic PaySim-style data and model results

## What was built

`src/ingestion/generate_paysim_like.py` creates PaySim-shaped data at any size (default 3.5 million rows, 743 hourly
steps, about 0.13% fraud) with the **same 11 columns as the Kaggle file**. It was calibrated on a real 2,119-row excerpt
you supplied (`data/raw/real_paysim_sample.csv`, hour 1 only, 14 fraud rows): amount and balance distributions per
transaction type, the mostly-unique sender names, and the fraud shape (fraud only in TRANSFER and CASH_OUT; typically a
TRANSFER that moves the whole balance to a mule, then a CASH_OUT of the same amount).

Hard cases are included on purpose: legitimate customers who withdraw everything, fraud that only partly drains an
account, and fraud whose receiver books balance. Without them any model scores about 100%.

```powershell
python -m src.ingestion.generate_paysim_like --rows 3500000 --out data\raw\paysim_synthetic.csv
python -m src.ml.train_paysim --rows 3500000 --real-sample data\raw\real_paysim_sample.csv
# real Kaggle file, once downloaded:
python -m src.ml.train_paysim --csv data\raw\PS_20174392719_1491204439457_log.csv
```

## Results (3.5M synthetic rows, time split 70/15/15, held-out last period)

Test period: 521,675 rows, 947 fraud (0.18%).

| Model | PR-AUC | ROC-AUC |
| --- | --- | --- |
| Rules only (baseline) | 0.012 | 0.837 |
| Isolation Forest | 0.299 | 0.984 |
| Random Forest | 0.921 | 0.998 |
| Boosted trees (HistGradientBoosting) | 0.898 | 0.999 |
| **Calibrated ensemble (used)** | **0.925** | **0.998** |

At the F1-optimal threshold chosen on validation: precision 0.992, recall 0.549 (520 of 947 frauds caught, 4 false
alarms). Ranking the top 2K transactions by score catches 96.7% of fraud. In practice the alert threshold (risk 30)
trades some precision for more recall; pick it by analyst capacity.

**Check on real rows:** the same model scored your 2,119 real PaySim rows (never used in training): at the alert
level it caught 13 of 14 frauds with 0 false alarms (PR-AUC 0.91). That is a very small, single-hour sample, so it is
encouraging, not proof.

## What these numbers do and don't mean

- The synthetic data copies PaySim's *patterns*. Strong results here mostly say the model learned "whole-balance drain
  to a mule". The same weakness exists in real PaySim, which is itself a simulation; published results on it are also
  near-perfect.
- This is **not** evidence of accuracy on real bank or card transactions. Real fraud is rarer, changes over time and
  has far less obvious signals.
- Boosted trees here are scikit-learn's HistGradientBoosting; XGBoost is used automatically if installed.
- Retrain on the full real Kaggle file for the numbers you quote in your report.
