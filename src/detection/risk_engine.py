"""Risk engine: blends supervised probability, anomaly score and rule hits into one
0-100 risk score, assigns a band, and explains the result.

    risk = 100 * (W_MODEL * P_fraud + W_ANOMALY * S_anomaly + W_RULES * R_rules)

P_fraud   calibrated probability from the Random Forest + boosted-tree ensemble
S_anomaly Isolation Forest score rescaled to 0..1 using the training distribution
R_rules   weighted share of fired rules (src/detection/rules.py)

Weights and band cut-offs are defaults. Tune them on a validation period so that the
HIGH + CRITICAL queues match the number of alerts your analysts can review.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.detection.rules import RULE_DESCRIPTIONS, evaluate_rules
from src.features.feature_spec import CLUSTER_FEATURES, FEATURE_COLUMNS, FEATURE_LABELS

W_MODEL, W_ANOMALY, W_RULES = 0.60, 0.25, 0.15
BAND_CUTS = {"MEDIUM": 30.0, "HIGH": 55.0, "CRITICAL": 80.0}
ALERT_MIN_SCORE = BAND_CUTS["MEDIUM"]
BAND_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def band_for(score: np.ndarray) -> np.ndarray:
    score = np.asarray(score, dtype=float)
    return np.select(
        [score >= BAND_CUTS["CRITICAL"], score >= BAND_CUTS["HIGH"], score >= BAND_CUTS["MEDIUM"]],
        ["CRITICAL", "HIGH", "MEDIUM"], default="LOW",
    )


def _matrix(f: pd.DataFrame, cols: list[str]) -> np.ndarray:
    return f[cols].to_numpy(dtype=float)


def model_probability(f: pd.DataFrame, artifact: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (rf_prob, boosted_prob, calibrated_ensemble_prob)."""
    X = _matrix(f, artifact["feature_columns"])
    p_rf = artifact["rf"].predict_proba(X)[:, 1]
    p_gb = artifact["boosted"].predict_proba(X)[:, 1]
    raw = (p_rf + p_gb) / 2.0
    cal = artifact.get("calibrator")
    return p_rf, p_gb, (cal.predict(raw) if cal is not None else raw)


def anomaly_score(f: pd.DataFrame, artifact: dict) -> np.ndarray:
    X = _matrix(f, artifact["feature_columns"])
    raw = -artifact["iso"].score_samples(X)
    lo, hi = artifact["iso_scale"]
    return np.clip((raw - lo) / max(hi - lo, 1e-9), 0.0, 1.0)


def cluster_ids(f: pd.DataFrame, artifact: dict) -> np.ndarray:
    Xc = artifact["cluster_scaler"].transform(_matrix(f, CLUSTER_FEATURES))
    return artifact["kmeans"].predict(Xc)


def model_drivers(f: pd.DataFrame, artifact: dict, top: int = 3, min_abs_z: float = 2.0) -> list[list[str]]:
    """Lightweight local explanation: features that are far from the legitimate norm,
    ranked by (model importance x distance). A cheap stand-in for SHAP at serving time."""
    cols = artifact["feature_columns"]
    X = _matrix(f, cols)
    mean = np.asarray(artifact["feature_stats"]["mean"])
    std = np.asarray(artifact["feature_stats"]["std"])
    imp = np.asarray(artifact["feature_importances"])
    z = np.clip((X - mean) / (std + 1e-9), -8, 8)
    contrib = np.abs(z) * imp
    out: list[list[str]] = []
    for i in range(len(f)):
        order = np.argsort(-contrib[i])[: top + 3]
        reasons = []
        for j in order:
            if abs(z[i, j]) < min_abs_z or cols[j].startswith("type_"):
                continue
            direction = "high" if z[i, j] > 0 else "low"
            reasons.append(f"{FEATURE_LABELS.get(cols[j], cols[j])} ({direction})")
            if len(reasons) == top:
                break
        out.append(reasons)
    return out


def score_frame(f: pd.DataFrame, artifact: dict, explain: bool = True) -> pd.DataFrame:
    """Score a feature frame. Returns one row per input row with all risk outputs."""
    _, _, p = model_probability(f, artifact)
    s = anomaly_score(f, artifact)
    r, fired = evaluate_rules(f)
    risk = 100.0 * np.clip(W_MODEL * p + W_ANOMALY * s + W_RULES * r, 0.0, 1.0)
    band = band_for(risk)
    out = pd.DataFrame({
        "fraud_probability": p, "anomaly_score": s, "rule_score": r,
        "risk_score": np.round(risk, 2), "risk_band": band,
        "cluster_id": cluster_ids(f, artifact).astype(int),
    }, index=f.index)
    drivers: list[list[str]] = [[] for _ in range(len(f))]
    if explain:
        flagged = np.flatnonzero(risk >= ALERT_MIN_SCORE)
        if len(flagged):
            sub = model_drivers(f.iloc[flagged], artifact)
            for k, i in enumerate(flagged):
                drivers[i] = sub[k]
    out["rule_codes"] = fired
    out["model_drivers"] = drivers
    out["reason_codes"] = [
        [f"RULE:{c}" for c in rc] + [f"MODEL:{d}" for d in dr] for rc, dr in zip(fired, drivers)
    ]
    return out


def describe_reasons(codes: list[str]) -> list[str]:
    """Turn stored reason codes into analyst-readable sentences."""
    text = []
    for c in codes:
        if c.startswith("RULE:"):
            code = c[5:]
            text.append(f"{code}: {RULE_DESCRIPTIONS.get(code, code)}")
        elif c.startswith("MODEL:"):
            text.append(f"Unusual: {c[6:]}")
        else:
            text.append(c)
    return text
