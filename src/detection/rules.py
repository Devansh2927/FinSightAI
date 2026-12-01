"""Rule engine: transparent, auditable fraud rules evaluated on the feature matrix.

Each rule has a weight; rule_score = min(1, sum of weights of the rules that fired).
Fired rule codes are stored with each alert so an investigator can see why it exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from src.features.feature_spec import STRUCTURING_LIMIT


@dataclass(frozen=True)
class Rule:
    code: str
    weight: float
    description: str
    test: Callable[[pd.DataFrame, np.ndarray], np.ndarray]


def _flag(f: pd.DataFrame, col: str) -> np.ndarray:
    return f[col].to_numpy(float) >= 0.5


RULES: list[Rule] = [
    Rule("VELOCITY_BURST", 0.35,
         "Four or more earlier transactions from the same account in the same hour",
         lambda f, amt: f["txn_count_1h"].to_numpy(float) >= 4),
    Rule("ACCOUNT_DRAIN", 0.30,
         "Transfer or cash-out moving at least 90% of the balance (amount of 5,000 or more)",
         lambda f, amt: (f["balance_drain_ratio"].to_numpy(float) >= 0.9)
         & (_flag(f, "type_transfer") | _flag(f, "type_cash_out")) & (amt >= 5_000)),
    Rule("NEW_DEVICE_HIGH_AMOUNT", 0.30,
         "Unregistered device with an amount at least 3 standard deviations above the customer's norm",
         lambda f, amt: _flag(f, "is_new_device") & (f["amount_zscore"].to_numpy(float) >= 3)),
    Rule("FOREIGN_IP_NEW_BENEFICIARY", 0.20,
         "Transfer to a first-time receiver from outside the customer's home country",
         lambda f, amt: _flag(f, "is_foreign_ip") & _flag(f, "is_new_beneficiary") & _flag(f, "type_transfer")),
    Rule("STRUCTURING_PATTERN", 0.35,
         "Second or later transfer within 24 hours just below the reporting limit",
         lambda f, amt: _flag(f, "type_transfer") & (amt >= 0.9 * STRUCTURING_LIMIT)
         & (amt < STRUCTURING_LIMIT) & (f["txn_count_24h"].to_numpy(float) >= 2)),
    Rule("NIGHT_NEW_BENEFICIARY", 0.15,
         "Night-time payment to a first-time receiver, well above the customer's usual amount",
         lambda f, amt: _flag(f, "is_night") & _flag(f, "is_new_beneficiary")
         & (f["amount_zscore"].to_numpy(float) >= 2)),
]

RULE_DESCRIPTIONS = {r.code: r.description for r in RULES}


def evaluate_rules(f: pd.DataFrame) -> tuple[np.ndarray, list[list[str]]]:
    """Return (rule_score in 0..1, list of fired rule codes per row)."""
    n = len(f)
    amt = np.expm1(f["amount_log"].to_numpy(float))
    score = np.zeros(n)
    fired: list[list[str]] = [[] for _ in range(n)]
    for rule in RULES:
        hit = np.asarray(rule.test(f, amt), dtype=bool)
        score += rule.weight * hit
        for i in np.flatnonzero(hit):
            fired[i].append(rule.code)
    return np.minimum(score, 1.0), fired
