"""Model training.

Protocol (see docs/ARCHITECTURE.md):
  * time-based split on `step` (70% train / 15% validation / 15% test), never random
  * class imbalance handled with class / sample weights inside the training fold only
  * Random Forest + boosted trees (XGBoost if installed, otherwise scikit-learn's
    HistGradientBoosting), averaged, then calibrated with isotonic regression fitted
    on the validation period
  * Isolation Forest for anomalies, K-Means for behaviour clusters
  * every headline metric is computed on the held-out test period only

Usage:
    python -m src.ml.train --synthetic 120000          # no database needed
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import (
    average_precision_score, confusion_matrix, f1_score, precision_score, recall_score,
    roc_auc_score, silhouette_score,
)
from sklearn.preprocessing import StandardScaler

from src.detection.rules import evaluate_rules
from src.features.feature_spec import CLUSTER_FEATURES, FEATURE_COLUMNS

DEFAULT_MODEL_PATH = Path("models/fraud_model.joblib")
MAX_POS_WEIGHT = 50.0
MAX_SUBSAMPLE_NEG = 400_000   # negatives kept (with every positive) for the forest, anomaly and cluster models


def split_by_time(steps: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    q70, q85 = np.quantile(steps, [0.70, 0.85])
    return steps <= q70, (steps > q70) & (steps <= q85), steps > q85


def make_boosted(pos_weight: float, seed: int, fast: bool):
    """Return (name, model, uses_eval_set). XGBoost when available."""
    try:
        from xgboost import XGBClassifier
        model = XGBClassifier(
            n_estimators=120 if fast else 400, learning_rate=0.06, max_depth=6, subsample=0.8,
            colsample_bytree=0.8, scale_pos_weight=pos_weight, eval_metric="aucpr",
            tree_method="hist", n_jobs=-1, random_state=seed, early_stopping_rounds=30,
        )
        return "xgboost", model, True
    except ImportError:
        model = HistGradientBoostingClassifier(
            max_iter=120 if fast else 300, learning_rate=0.07, max_depth=6, random_state=seed)
        return "hist_gradient_boosting", model, False


def _ranking_metrics(y: np.ndarray, score: np.ndarray, amount: np.ndarray, threshold: float | None) -> dict:
    out = {
        "average_precision": float(average_precision_score(y, score)),
        "roc_auc": float(roc_auc_score(y, score)),
    }
    n_pos = int(y.sum())
    order = np.argsort(-score)
    for label, k in (("top_k_equals_positives", n_pos), ("top_2k", 2 * n_pos)):
        k = max(1, min(k, len(y)))
        hit = y[order[:k]].sum()
        out[f"precision_{label}"] = float(hit / k)
        out[f"recall_{label}"] = float(hit / max(n_pos, 1))
    if threshold is not None:
        pred = (score >= threshold).astype(int)
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        out.update({
            "threshold": float(threshold),
            "precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred, zero_division=0)),
            "f1": float(f1_score(y, pred, zero_division=0)),
            "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
            "fraud_value_caught": float(amount[(pred == 1) & (y == 1)].sum() / max(amount[y == 1].sum(), 1e-9)),
            "alerts_per_true_fraud": float(pred.sum() / max(tp, 1)),
        })
    return out


def _best_f1_threshold(y: np.ndarray, score: np.ndarray) -> float:
    cands = np.unique(np.quantile(score, np.linspace(0.5, 0.9995, 200)))
    best_t, best_f = 0.5, -1.0
    for t in cands:
        f = f1_score(y, (score >= t).astype(int), zero_division=0)
        if f > best_f:
            best_t, best_f = float(t), f
    return best_t


def train_subsample(y_tr: np.ndarray, rng: np.random.Generator, max_neg: int = MAX_SUBSAMPLE_NEG) -> np.ndarray:
    """Indices (into the training rows) of every positive plus at most `max_neg` negatives."""
    pos = np.flatnonzero(y_tr == 1)
    neg = np.flatnonzero(y_tr == 0)
    if len(neg) > max_neg:
        neg = np.sort(rng.choice(neg, size=max_neg, replace=False))
    return np.sort(np.concatenate([pos, neg]))


def train_models(features: pd.DataFrame, y: np.ndarray, steps: np.ndarray, seed: int = 42,
                 fast: bool = False) -> dict:
    """Train everything and return the artifact dictionary that the API loads."""
    X = features[FEATURE_COLUMNS].to_numpy(dtype=float)
    y = np.asarray(y, dtype=int)
    steps = np.asarray(steps)
    amount = np.expm1(features["amount_log"].to_numpy(float))

    tr, va, te = split_by_time(steps)
    for name, m in (("train", tr), ("validation", va), ("test", te)):
        if y[m].sum() < 5:
            raise ValueError(
                f"Only {int(y[m].sum())} fraud rows in the {name} period. Use more rows or a higher fraud rate.")

    n_pos, n_neg = int(y[tr].sum()), int((1 - y[tr]).sum())
    pos_weight = float(min(n_neg / max(n_pos, 1), MAX_POS_WEIGHT))

    # Large data: the forest, anomaly and cluster models see every fraud row but only a random subset
    # of legitimate rows (the boosted model below still trains on all rows).
    rng = np.random.default_rng(seed)
    X_tr_all, y_tr_all = X[tr], y[tr]
    sub = train_subsample(y_tr_all, rng)
    X_sub, y_sub = X_tr_all[sub], y_tr_all[sub]

    rf = RandomForestClassifier(
        n_estimators=60 if fast else 150, max_depth=14, min_samples_leaf=3,
        class_weight="balanced_subsample", n_jobs=-1, random_state=seed)
    rf.fit(X_sub, y_sub)

    boost_name, boosted, uses_eval = make_boosted(pos_weight, seed, fast)
    if uses_eval:
        boosted.fit(X[tr], y[tr], eval_set=[(X[va], y[va])], verbose=False)
    else:
        boosted.fit(X[tr], y[tr], sample_weight=np.where(y[tr] == 1, pos_weight, 1.0))

    iso = IsolationForest(n_estimators=100 if fast else 200, contamination="auto",
                          random_state=seed, n_jobs=-1)
    X_iso = X_tr_all[sub][y_sub == 0]
    iso.fit(X_iso)
    iso_raw_tr = -iso.score_samples(X_iso)
    iso_scale = (float(np.median(iso_raw_tr)), float(np.quantile(iso_raw_tr, 0.999)))

    Xc_all = features[CLUSTER_FEATURES].to_numpy(dtype=float)
    Xc_train_all = Xc_all[tr]
    km_idx = np.sort(rng.choice(len(Xc_train_all), size=min(150_000, len(Xc_train_all)), replace=False))
    scaler = StandardScaler().fit(Xc_train_all[km_idx])
    Xc_tr = scaler.transform(Xc_train_all[km_idx])
    sil_idx = rng.choice(len(Xc_tr), size=min(6000, len(Xc_tr)), replace=False)
    best_k, best_sil = 4, -1.0
    for k in (4, 5, 6, 7):
        km = KMeans(n_clusters=k, n_init=3, random_state=seed).fit(Xc_tr)
        sil = silhouette_score(Xc_tr[sil_idx], km.labels_[sil_idx])
        if sil > best_sil:
            best_k, best_sil = k, float(sil)
    kmeans = KMeans(n_clusters=best_k, n_init=5, random_state=seed).fit(Xc_tr)

    p_rf_va, p_gb_va = rf.predict_proba(X[va])[:, 1], boosted.predict_proba(X[va])[:, 1]
    raw_va = (p_rf_va + p_gb_va) / 2.0
    calibrator = IsotonicRegression(out_of_bounds="clip").fit(raw_va, y[va])
    cal_va = calibrator.predict(raw_va)
    threshold = _best_f1_threshold(y[va], cal_va)

    p_rf_te, p_gb_te = rf.predict_proba(X[te])[:, 1], boosted.predict_proba(X[te])[:, 1]
    raw_te = (p_rf_te + p_gb_te) / 2.0
    cal_te = calibrator.predict(raw_te)
    iso_te = np.clip((-iso.score_samples(X[te]) - iso_scale[0]) / max(iso_scale[1] - iso_scale[0], 1e-9), 0, 1)
    rule_te, _ = evaluate_rules(features.iloc[np.flatnonzero(te)])

    metrics = {
        "split": {
            "train_rows": int(tr.sum()), "validation_rows": int(va.sum()), "test_rows": int(te.sum()),
            "train_fraud": int(y[tr].sum()), "validation_fraud": int(y[va].sum()), "test_fraud": int(y[te].sum()),
            "test_fraud_rate": float(y[te].mean()),
        },
        "test": {
            "random_forest": _ranking_metrics(y[te], p_rf_te, amount[te], None),
            boost_name: _ranking_metrics(y[te], p_gb_te, amount[te], None),
            "ensemble_calibrated": _ranking_metrics(y[te], cal_te, amount[te], threshold),
            "isolation_forest": _ranking_metrics(y[te], iso_te, amount[te], None),
            "rules_only_baseline": _ranking_metrics(y[te], rule_te, amount[te], None),
        },
        "boosted_model": boost_name,
        "decision_threshold": threshold,
        "kmeans": {"k": best_k, "silhouette": best_sil},
        "note": ("All metrics are from the held-out final time period. If the data is synthetic, "
                 "they show the pipeline works, not real-world accuracy."),
    }

    cl_tr = kmeans.predict(scaler.transform(Xc_train_all))
    metrics["kmeans"]["clusters"] = [
        {"cluster": int(c), "size": int((cl_tr == c).sum()), "fraud_rate": float(y_tr_all[cl_tr == c].mean())}
        for c in range(best_k)
    ]

    legit = X_iso
    importances = rf.feature_importances_
    metrics["top_features"] = [
        {"feature": FEATURE_COLUMNS[i], "importance": float(importances[i])}
        for i in np.argsort(-importances)[:10]
    ]

    return {
        "rf": rf, "boosted": boosted, "boosted_name": boost_name, "iso": iso, "iso_scale": iso_scale,
        "kmeans": kmeans, "cluster_scaler": scaler, "calibrator": calibrator,
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_stats": {"mean": legit.mean(axis=0).tolist(), "std": legit.std(axis=0).tolist()},
        "feature_importances": importances.tolist(),
        "decision_threshold": threshold, "metrics": metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "versions": {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
                     "numpy": np.__version__, "pandas": pd.__version__},
    }


def save_artifact(artifact: dict, path: Path = DEFAULT_MODEL_PATH) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, path, compress=3)
    (path.parent / "metrics.json").write_text(json.dumps(artifact["metrics"], indent=2))


def load_artifact(path: Path = DEFAULT_MODEL_PATH) -> dict:
    artifact = joblib.load(path)
    trained = artifact.get("versions", {}).get("scikit_learn")
    if trained and trained != sklearn.__version__:
        print(f"WARNING: model trained with scikit-learn {trained}, running {sklearn.__version__}. "
              "Retrain (python -m src.ml.train) if predictions look wrong.", file=sys.stderr)
    return artifact


def main() -> None:
    from src.features.build_features import build_features
    from src.ingestion.generate_data import generate_dataset

    ap = argparse.ArgumentParser(description="Train the fraud models")
    ap.add_argument("--synthetic", type=int, default=120_000, help="rows of synthetic data to train on")
    ap.add_argument("--fraud-rate", type=float, default=0.01)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=DEFAULT_MODEL_PATH)
    ap.add_argument("--fast", action="store_true", help="smaller models, for tests and CI")
    a = ap.parse_args()

    t = generate_dataset(a.synthetic, a.fraud_rate, a.seed)
    tx = t["transactions"]
    feats = build_features(tx, t["customers"], t["customer_devices"])
    artifact = train_models(feats, tx["is_fraud"].to_numpy(), tx["step"].to_numpy(), a.seed, a.fast)
    save_artifact(artifact, a.out)
    ens = artifact["metrics"]["test"]["ensemble_calibrated"]
    print(f"saved {a.out}  PR-AUC {ens['average_precision']:.3f}  "
          f"precision {ens['precision']:.3f}  recall {ens['recall']:.3f}")


if __name__ == "__main__":
    main()
