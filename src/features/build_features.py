"""Feature engineering.

Two stages, deliberately split so the batch pipeline and the live API share the
exact same maths:

1. History features (velocity, behavioural baseline, new-device ...). In batch these
   come from vectorised window arithmetic over the whole table; online they come from
   one SQL query per transaction (see backend/services/fraud_service.py).
2. Row features (amount, balance drain, balance errors, time of day ...), computed
   by `add_row_features` from the raw fields plus the history columns.

History is always *prior* data: a transaction never sees itself or the future, so
there is no label or time leakage in the baselines.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.feature_spec import (
    BASE_COLUMNS, FEATURE_COLUMNS, HISTORY_COLUMNS, MAX_STEP, NO_HISTORY_HOURS, TYPES, WINDOW_24H,
)

_KEY_SPAN = 10_000  # (account_code * _KEY_SPAN + step) orders rows by account then time


def empty_history() -> dict[str, float]:
    """History for a customer with no earlier transactions."""
    return {
        "prior_txn_count": 0.0, "txn_count_1h": 0.0, "txn_count_24h": 0.0, "amount_sum_24h": 0.0,
        "hours_since_prev": NO_HISTORY_HOURS, "prior_amount_mean": 0.0, "prior_amount_std": 0.0,
        "is_new_beneficiary": 0.0, "is_new_device": 0.0, "is_foreign_ip": 0.0,
    }


def compute_history_features(tx: pd.DataFrame, customers: pd.DataFrame | None = None,
                             registered_devices: pd.DataFrame | None = None) -> pd.DataFrame:
    """Vectorised history features for every row of `tx` (index preserved).

    tx needs: txn_id, step, amount, name_orig, name_dest and optionally device_id, ip_country.
    customers (customer_id, country_code) enables is_foreign_ip.
    registered_devices (customer_id, device_id) enables is_new_device.
    """
    tx = tx.reset_index(drop=True)
    if len(tx) and int(tx["step"].max()) > MAX_STEP:
        raise ValueError(f"step values above {MAX_STEP} are not supported")

    order = tx.sort_values(["name_orig", "step", "txn_id"], kind="stable")
    pos = order.index.to_numpy()                       # positions in the original frame
    d = order.reset_index(drop=True)
    n = len(d)
    idx = np.arange(n)

    codes = pd.factorize(d["name_orig"])[0].astype(np.int64)
    step = d["step"].to_numpy(np.int64)
    key = codes * _KEY_SPAN + step
    amount = d["amount"].to_numpy(float)
    cs = np.concatenate([[0.0], np.cumsum(amount)])
    cs2 = np.concatenate([[0.0], np.cumsum(amount * amount)])

    first = np.searchsorted(codes, codes, side="left")  # first row of each account
    prior = idx - first

    lo_hour = np.searchsorted(key, key, side="left")
    lo_day = np.searchsorted(key, key - WINDOW_24H, side="left")
    count_1h = idx - lo_hour
    count_24h = idx - lo_day
    sum_24h = cs[idx] - cs[lo_day]

    with np.errstate(divide="ignore", invalid="ignore"):
        s_prior = cs[idx] - cs[first]
        s2_prior = cs2[idx] - cs2[first]
        mean = np.where(prior > 0, s_prior / np.maximum(prior, 1), 0.0)
        var = np.where(prior > 0, s2_prior / np.maximum(prior, 1) - mean ** 2, 0.0)
    std = np.where(prior > 1, np.sqrt(np.maximum(var, 0.0)), 0.0)  # one point has no spread

    prev_step = np.concatenate([[0], step[:-1]])
    hours_since = np.where(prior > 0, step - prev_step, NO_HISTORY_HOURS)

    new_benef = (d.groupby(["name_orig", "name_dest"]).cumcount() == 0).astype(float).to_numpy()

    is_new_device = np.zeros(n)
    if "device_id" in d and registered_devices is not None and len(registered_devices):
        known = set(registered_devices["customer_id"].astype(str) + "|" + registered_devices["device_id"].astype(str))
        pair = d["name_orig"].astype(str) + "|" + d["device_id"].astype(str)
        has_device = d["device_id"].notna().to_numpy()
        is_new_device = (has_device & ~pair.isin(known).to_numpy()).astype(float)

    is_foreign = np.zeros(n)
    if "ip_country" in d and customers is not None and len(customers):
        home = d["name_orig"].map(customers.set_index("customer_id")["country_code"])
        ip = d["ip_country"]
        is_foreign = (ip.notna() & home.notna() & (ip != home)).to_numpy().astype(float)

    out = pd.DataFrame({
        "prior_txn_count": prior.astype(float),
        "txn_count_1h": count_1h.astype(float),
        "txn_count_24h": count_24h.astype(float),
        "amount_sum_24h": sum_24h,
        "hours_since_prev": hours_since.astype(float),
        "prior_amount_mean": mean,
        "prior_amount_std": std,
        "is_new_beneficiary": new_benef,
        "is_new_device": is_new_device,
        "is_foreign_ip": is_foreign,
    })[HISTORY_COLUMNS]
    result = pd.DataFrame(np.nan, index=range(n), columns=HISTORY_COLUMNS)
    result.iloc[pos] = out.to_numpy()
    return result


def _signed_log(x: np.ndarray) -> np.ndarray:
    return np.sign(x) * np.log1p(np.abs(x))


def add_row_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return the model feature matrix for rows that carry BASE_COLUMNS + HISTORY_COLUMNS."""
    ttype = df["type"].astype(str)
    amount = df["amount"].to_numpy(float)
    old_o = df["old_balance_org"].to_numpy(float)
    new_o = df["new_balance_org"].to_numpy(float)
    old_d = df["old_balance_dest"].to_numpy(float)
    new_d = df["new_balance_dest"].to_numpy(float)
    is_in = ttype.eq("CASH_IN").to_numpy()
    credits_dest = ttype.isin(["TRANSFER", "CASH_OUT"]).to_numpy()
    merchant = df["name_dest"].astype(str).str.startswith("M").to_numpy()

    expected_new_o = np.where(is_in, old_o + amount, old_o - amount)
    expected_new_d = np.where(credits_dest, old_d + amount, old_d)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(old_o > 0, amount / np.where(old_o > 0, old_o, 1.0), 0.0)
    ratio = np.where(is_in, 0.0, np.clip(ratio, 0.0, 5.0))

    hour = (df["step"].to_numpy(np.int64) % 24).astype(float)
    n_prior = df["prior_txn_count"].to_numpy(float)
    mean = df["prior_amount_mean"].to_numpy(float)
    std = df["prior_amount_std"].to_numpy(float)
    eff_std = np.maximum(std, 0.1 * mean + 1.0)
    z = np.where(n_prior >= 3, (amount - mean) / eff_std, 0.0)

    feats = {
        "amount_log": np.log1p(amount),
        "balance_drain_ratio": ratio,
        "orig_balance_error": _signed_log(expected_new_o - new_o),
        "dest_balance_error": _signed_log(expected_new_d - new_d),
        "orig_zero_after": ((new_o <= 0) & (old_o > 0) & ~is_in).astype(float),
        "dest_old_zero": ((old_d == 0) & ~merchant).astype(float),
        "is_dest_merchant": merchant.astype(float),
        "is_exact_drain": ((old_o > 0) & (np.abs(amount - old_o) < 0.01) & ~is_in).astype(float),
        "orig_old_zero": (old_o <= 0).astype(float),
        "amount_exceeds_balance": ((amount > old_o + 0.01) & ~is_in).astype(float),
        "dest_books_balance": (credits_dest & (np.abs(new_d - (old_d + amount)) < 0.01)).astype(float),
        "dest_new_zero": ((new_d <= 0) & ~merchant).astype(float),
        "hour_of_day": hour,
        "is_night": (hour < 6).astype(float),
        "prior_txn_count": n_prior,
        "txn_count_1h": df["txn_count_1h"].to_numpy(float),
        "txn_count_24h": df["txn_count_24h"].to_numpy(float),
        "amount_sum_24h_log": np.log1p(df["amount_sum_24h"].to_numpy(float)),
        "hours_since_prev": df["hours_since_prev"].to_numpy(float),
        "amount_zscore": np.clip(z, -10, 10),
        "is_new_beneficiary": df["is_new_beneficiary"].to_numpy(float),
        "is_new_device": df["is_new_device"].to_numpy(float),
        "is_foreign_ip": df["is_foreign_ip"].to_numpy(float),
    }
    for t in TYPES:
        feats[f"type_{t.lower()}"] = (ttype == t).to_numpy().astype(float)
    return pd.DataFrame(feats, index=df.index)[FEATURE_COLUMNS]


def build_features(tx: pd.DataFrame, customers: pd.DataFrame | None = None,
                   registered_devices: pd.DataFrame | None = None) -> pd.DataFrame:
    """Full batch feature matrix, one row per transaction, aligned to tx's row order."""
    tx = tx.reset_index(drop=True)
    hist = compute_history_features(tx, customers, registered_devices)
    base = tx[BASE_COLUMNS]
    return add_row_features(pd.concat([base, hist], axis=1))


def online_features(tx: dict, history: dict | None = None) -> pd.DataFrame:
    """One-row feature matrix for a transaction that is being scored right now."""
    row = {c: tx.get(c) for c in BASE_COLUMNS}
    row.update(empty_history())
    if history:
        row.update(history)
    return add_row_features(pd.DataFrame([row]))
