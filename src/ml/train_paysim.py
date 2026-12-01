"""Train and evaluate on PaySim-shaped data of any size, in memory, without a database.

    python -m src.ml.train_paysim --rows 3500000                          # synthetic, PaySim-like
    python -m src.ml.train_paysim --csv data/raw/PS_20174392719_1491204439457_log.csv   # real Kaggle file
    python -m src.ml.train_paysim --rows 3500000 --real-sample path/to/real_excerpt.csv

`--csv` accepts the real Kaggle file (about 6.4 million rows) or a file made by
`python -m src.ingestion.generate_paysim_like`. `--real-sample` additionally scores a
small file of *real* rows with the trained model and records the result in metrics.json.
The saved model is the one the API serves (models/fraud_model.joblib).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score

from src.detection.risk_engine import ALERT_MIN_SCORE, BAND_CUTS, score_frame
from src.features.build_features import build_features
from src.ingestion.generate_data import PAYSIM_COLUMNS
from src.ingestion.generate_paysim_like import generate_paysim_like, to_platform_columns
from src.ml.train import DEFAULT_MODEL_PATH, save_artifact, train_models


def _log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def load_paysim(path: str | Path) -> pd.DataFrame:
    """Read any PaySim-format CSV into platform column names (plus txn_id)."""
    raw = pd.read_csv(path)
    missing = set(PAYSIM_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"Not a PaySim file; missing columns: {sorted(missing)}")
    return _with_ids(to_platform_columns(raw[list(PAYSIM_COLUMNS)]))


def _with_ids(tx: pd.DataFrame) -> pd.DataFrame:
    tx = tx.reset_index(drop=True)
    tx.insert(0, "txn_id", np.arange(1, len(tx) + 1, dtype=np.int64))
    return tx


def evaluate_on_file(artifact: dict, path: str | Path) -> dict:
    """Score a (small) file of real PaySim rows with the trained model and report honest metrics."""
    tx = load_paysim(path)
    feats = build_features(tx)
    res = score_frame(feats, artifact, explain=False)
    y = tx["is_fraud"].to_numpy(int)
    prob = res["fraud_probability"].to_numpy(float)
    risk = res["risk_score"].to_numpy(float)
    out = {"file_rows": int(len(tx)), "fraud_rows": int(y.sum()),
           "steps_covered": [int(tx["step"].min()), int(tx["step"].max())]}
    if y.sum() and y.sum() < len(y):
        out["average_precision"] = float(average_precision_score(y, prob))
        out["roc_auc"] = float(roc_auc_score(y, prob))
    for name, thr in (("alert_at_risk_30", ALERT_MIN_SCORE), ("high_at_risk_55", BAND_CUTS["HIGH"])):
        pred = (risk >= thr).astype(int)
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        out[name] = {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
                     "precision": float(tp / max(tp + fp, 1)), "recall": float(tp / max(tp + fn, 1))}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Train fraud models on PaySim-shaped data")
    ap.add_argument("--rows", type=int, default=3_500_000, help="synthetic rows (ignored with --csv)")
    ap.add_argument("--fraud-rate", type=float, default=0.0013)
    ap.add_argument("--csv", type=Path, default=None, help="PaySim-format CSV (real or synthetic)")
    ap.add_argument("--real-sample", type=Path, default=None, help="small file of real rows for an extra check")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=DEFAULT_MODEL_PATH)
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()

    if a.csv:
        _log(f"Reading {a.csv} ...")
        tx = load_paysim(a.csv)
        source = f"file:{a.csv.name}"
    else:
        _log(f"Generating {a.rows:,} PaySim-like rows ...")
        tx = _with_ids(to_platform_columns(generate_paysim_like(a.rows, a.fraud_rate, a.seed)))
        source = "synthetic PaySim-like (calibrated on a real excerpt)"
    _log(f"{len(tx):,} rows, {int(tx['is_fraud'].sum()):,} fraud ({tx['is_fraud'].mean():.3%})")

    _log("Building features ...")
    feats = build_features(tx)
    y, steps = tx["is_fraud"].to_numpy(), tx["step"].to_numpy()
    del tx

    _log("Training (time-based split 70/15/15) ...")
    t0 = time.time()
    artifact = train_models(feats, y, steps, a.seed, a.fast)
    _log(f"Training took {time.time() - t0:.0f}s")
    artifact["metrics"]["data_source"] = source

    if a.real_sample:
        _log(f"Scoring real rows from {a.real_sample} ...")
        artifact["metrics"]["real_sample_check"] = evaluate_on_file(artifact, a.real_sample)

    save_artifact(artifact, a.out)
    m = artifact["metrics"]
    for name, r in m["test"].items():
        extra = f"  precision {r['precision']:.4f}  recall {r['recall']:.4f}" if "precision" in r else ""
        _log(f"test {name:22s} PR-AUC {r['average_precision']:.4f}  ROC-AUC {r['roc_auc']:.4f}{extra}")
    if "real_sample_check" in m:
        _log("real sample: " + json.dumps(m["real_sample_check"]))
    _log(f"saved {a.out}")


if __name__ == "__main__":
    main()
