"""ETL: bring PaySim-shaped data into the database.

Two sources are supported:
  * the synthetic generator (src/ingestion/generate_data.py) - includes customers,
    devices and IP countries, so every platform feature works
  * the real PaySim CSV from Kaggle - only the 11 PaySim columns exist, so customers
    and merchants are derived from the account names and the device / IP fields are empty
"""
from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np
import pandas as pd

from src.ingestion.generate_data import PAYSIM_COLUMNS
from src.ingestion.reference_data import (
    CHANNEL_BY_TYPE, COUNTRY_CODES, COUNTRY_TIER, DEFAULT_START_DATE, MCC_CODES,
)

TRANSACTION_COLUMNS = [
    "txn_id", "step", "txn_ts", "type", "amount", "name_orig", "old_balance_org", "new_balance_org",
    "name_dest", "old_balance_dest", "new_balance_dest", "channel", "device_id", "ip_country",
    "is_fraud", "is_flagged_fraud",
]


def read_paysim_csv(path: str | Path, sample: int | None = None, seed: int = 42,
                    start_date: str = DEFAULT_START_DATE) -> pd.DataFrame:
    """Read the Kaggle PaySim file and map it to the platform's transaction columns.

    sample: keep every fraud row plus a random subset of legitimate rows so that
    `sample` rows remain. This raises the fraud share (documented in the README) but
    keeps enough fraud to train on and fits free database tiers.
    """
    return prepare_paysim_frame(pd.read_csv(path), sample=sample, seed=seed, start_date=start_date)


def prepare_paysim_frame(raw: pd.DataFrame, sample: int | None = None, seed: int = 42,
                         start_date: str = DEFAULT_START_DATE) -> pd.DataFrame:
    """Map a PaySim-shaped DataFrame (Kaggle file or generated) to the platform's columns."""
    missing = set(PAYSIM_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"Not a PaySim file; missing columns: {sorted(missing)}")
    tx = raw[list(PAYSIM_COLUMNS)].rename(columns=PAYSIM_COLUMNS)
    if sample and sample < len(tx):
        fraud = tx[tx["is_fraud"] == 1]
        legit = tx[tx["is_fraud"] == 0].sample(n=max(sample - len(fraud), 0), random_state=seed)
        tx = pd.concat([fraud, legit]).sort_values("step", kind="stable")
    tx = tx.reset_index(drop=True)
    tx.insert(0, "txn_id", np.arange(1, len(tx) + 1, dtype=np.int64))
    rng = np.random.default_rng(seed)
    tx["txn_ts"] = (pd.Timestamp(start_date) + pd.to_timedelta(tx["step"], unit="h")
                    + pd.to_timedelta(rng.integers(0, 60, len(tx)), unit="m"))
    chan = np.empty(len(tx), dtype=object)
    for t, (opts, p) in CHANNEL_BY_TYPE.items():
        mask = (tx["type"] == t).to_numpy()
        chan[mask] = rng.choice(opts, size=int(mask.sum()), p=p)
    tx["channel"] = chan
    tx["device_id"] = None
    tx["ip_country"] = None
    return tx[TRANSACTION_COLUMNS]


def _hash_pick(name: str, options: list):
    return options[zlib.crc32(name.encode()) % len(options)]


def derive_reference_tables(tx: pd.DataFrame, start_date: str = DEFAULT_START_DATE) -> dict[str, pd.DataFrame]:
    """Customers / merchants for data that has none (real PaySim). Attributes are
    deterministic functions of the account name, so they are reproducible but synthetic."""
    names = pd.unique(pd.concat([tx["name_orig"], tx["name_dest"]]))
    cust = [n for n in names if str(n).startswith("C")]
    mer = [n for n in names if str(n).startswith("M")]
    codes = [_hash_pick(n, COUNTRY_CODES) for n in cust]
    customers = pd.DataFrame({
        "customer_id": cust,
        "full_name": None,
        "country_code": codes,
        "kyc_level": [1 + zlib.crc32(n.encode()) % 3 for n in cust],
        "risk_segment": ["HIGH" if COUNTRY_TIER[c] == 3 else "MEDIUM" if COUNTRY_TIER[c] == 2 else "LOW" for c in codes],
        "onboarded_at": pd.Timestamp(start_date) - pd.Timedelta(days=365),
    })
    merchants = pd.DataFrame({
        "merchant_id": mer,
        "merchant_name": [f"Merchant {n}" for n in mer],
        "mcc": [_hash_pick(n, MCC_CODES) for n in mer],
        "country_code": [_hash_pick(n, COUNTRY_CODES) for n in mer],
        "merchant_risk_tier": [1 + zlib.crc32(n.encode()) % 3 for n in mer],
    })
    empty_dev = pd.DataFrame(columns=["device_id", "os", "first_seen_at"])
    empty_cd = pd.DataFrame(columns=["customer_id", "device_id", "registered_at"])
    return {"transactions": tx, "customers": customers, "merchants": merchants,
            "devices": empty_dev, "customer_devices": empty_cd}


def load_tables(db, tables: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Insert in foreign-key order. Returns row counts."""
    counts = {}
    order = ["customers", "merchants", "devices", "customer_devices", "transactions"]
    for name in order:
        df = tables.get(name)
        if df is None or len(df) == 0:
            counts[name] = 0
            continue
        if name == "transactions":
            df = df[TRANSACTION_COLUMNS]
        db.write_df(df, name)
        counts[name] = len(df)
    return counts
