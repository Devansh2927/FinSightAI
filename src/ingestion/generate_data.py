"""Synthetic, PaySim-shaped data generator.

Why this exists: the public PaySim file has almost one transaction per customer, so
customer-history features (velocity, behavioural baselines, new-device checks) have
nothing to work on. This generator produces the same 11 PaySim columns plus device,
IP-country and channel fields, with *repeat* customers and four injected fraud
patterns, so every module of the platform can be demonstrated end to end.

Fraud patterns (all labelled is_fraud = 1):
  * account takeover  - new device + foreign IP, TRANSFER draining the balance to a mule,
                        followed by the mule's CASH_OUT
  * card testing      - burst of tiny PAYMENTs to many merchants within a couple of hours
  * structuring       - several TRANSFERs just below the reporting limit within a day
Legitimate "hard negatives" (large transfers, new devices, travel) are mixed in so the
task is not trivially separable.

The output is simulated. Report it as simulated; do not present model scores on it as
real-world performance.
"""
from __future__ import annotations

import argparse
import heapq
from pathlib import Path

import numpy as np
import pandas as pd

from src.features.feature_spec import STRUCTURING_LIMIT
from src.ingestion.reference_data import (
    CHANNEL_BY_TYPE, COUNTRIES, COUNTRY_TIER, DEFAULT_START_DATE, FIRST_NAMES, LAST_NAMES,
    MCC_CODES, N_STEPS,
)

LEGIT_TYPES = ["PAYMENT", "CASH_IN", "CASH_OUT", "TRANSFER", "DEBIT"]
LEGIT_TYPE_P = np.array([0.36, 0.24, 0.26, 0.12, 0.02])
AMOUNT_MULT = {"PAYMENT": 0.6, "CASH_IN": 2.0, "CASH_OUT": 1.5, "TRANSFER": 2.5, "DEBIT": 0.3}
HOUR_WEIGHTS = np.array([1, 1, 1, 1, 1, 2, 3, 5, 7, 8, 8, 8, 8, 8, 8, 8, 8, 9, 9, 9, 8, 6, 4, 2], dtype=float)
HOUR_WEIGHTS /= HOUR_WEIGHTS.sum()
OS_NAMES = ["Android", "iOS", "Windows", "macOS"]


def generate_dataset(n_rows: int = 200_000, fraud_rate: float = 0.01, seed: int = 42,
                     start_date: str = DEFAULT_START_DATE) -> dict[str, pd.DataFrame]:
    """Return {'transactions', 'customers', 'merchants', 'devices', 'customer_devices'}."""
    if n_rows < 1000:
        raise ValueError("n_rows must be at least 1000")
    if not 0 < fraud_rate < 0.2:
        raise ValueError("fraud_rate must be between 0 and 0.2")

    rng = np.random.default_rng(seed)
    start = pd.Timestamp(start_date)

    n_cust = max(500, n_rows // 12)
    n_mer = max(50, n_cust // 20)
    n_mule = max(10, n_cust // 100)
    n_real = n_cust - n_mule  # customers [n_real, n_cust) are mule accounts

    cust_ids = [f"C{1_000_000_000 + i}" for i in range(n_cust)]
    mer_ids = [f"M{2_000_000_000 + i}" for i in range(n_mer)]

    codes = [c[0] for c in COUNTRIES]
    probs = np.array([c[3] for c in COUNTRIES], dtype=float)
    probs /= probs.sum()
    home_idx = rng.choice(len(codes), size=n_cust, p=probs)
    home = [codes[i] for i in home_idx]

    typical = np.exp(rng.normal(7.2, 0.7, n_cust))          # median about 1,350
    balance = typical * rng.uniform(8, 60, n_cust)
    activity = rng.gamma(0.8, 1.0, n_cust)
    activity[n_real:] = 0.0                                   # mules only appear in fraud
    activity_p = activity / activity.sum()
    has_second_device = rng.random(n_cust) < 0.3

    n_slots = int(n_rows * 1.03) + 200
    steps = np.sort(np.minimum(
        rng.integers(0, N_STEPS // 24 + 1, n_slots) * 24 + rng.choice(24, size=n_slots, p=HOUR_WEIGHTS),
        N_STEPS - 1,
    ))
    slot_cust = rng.choice(n_cust, size=n_slots, p=activity_p)
    slot_type = rng.choice(len(LEGIT_TYPES), size=n_slots, p=LEGIT_TYPE_P)
    slot_noise = rng.lognormal(0.0, 0.55, n_slots)
    slot_u = rng.random((n_slots, 8))
    slot_mer = rng.integers(0, n_mer, n_slots)
    slot_dest = rng.integers(0, n_real, n_slots)
    slot_event = rng.random(n_slots)

    p_ato, p_burst, p_struct = 0.25 * fraud_rate, 0.043 * fraud_rate, 0.057 * fraud_rate

    cols: dict[str, list] = {k: [] for k in (
        "step", "type", "amount", "orig", "old_o", "new_o", "dest", "old_d", "new_d",
        "fraud", "device", "ip")}
    new_dev_counter = [0]
    pending: list[tuple] = []
    seq = [0]

    def foreign(home_code: str) -> str:
        c = codes[int(rng.integers(len(codes)))]
        return c if c != home_code else codes[(codes.index(c) + 1) % len(codes)]

    def registered_device(i: int) -> str:
        k = int(rng.integers(2)) if has_second_device[i] else 0
        return f"D{i}-{k}"

    def unregistered_device(i: int) -> str:
        new_dev_counter[0] += 1
        return f"D{i}-n{new_dev_counter[0]}"

    def emit(step, ttype, o, dest_kind, d, amount, fraud, device, ip) -> float:
        """Append one row, updating balances. Returns the amount actually moved (0 = skipped)."""
        old_o = float(balance[o])
        amount = round(float(amount), 2)
        if ttype == "CASH_IN":
            new_o = old_o + amount
        else:
            amount = min(amount, round(old_o, 2))
            if amount < 1.0:
                return 0.0
            new_o = old_o - amount
        balance[o] = new_o
        if dest_kind == "C":
            old_d = float(balance[d])
            if ttype in ("TRANSFER", "CASH_OUT"):
                balance[d] = old_d + amount
            new_d = float(balance[d])
            dest_name = cust_ids[d]
        else:
            old_d = new_d = 0.0
            dest_name = mer_ids[d]
        cols["step"].append(int(step)); cols["type"].append(ttype); cols["amount"].append(amount)
        cols["orig"].append(cust_ids[o]); cols["old_o"].append(round(old_o, 2)); cols["new_o"].append(round(new_o, 2))
        cols["dest"].append(dest_name); cols["old_d"].append(round(old_d, 2)); cols["new_d"].append(round(new_d, 2))
        cols["fraud"].append(int(fraud)); cols["device"].append(device); cols["ip"].append(ip)
        return amount

    def push(due, kind, payload):
        seq[0] += 1
        heapq.heappush(pending, (int(due), seq[0], kind, payload))

    def run_scheduled(step, kind, payload):
        if kind == "MULE":
            m = payload
            if balance[m] < 1000:
                return
            emit(step, "CASH_OUT", m, "C", int(rng.integers(0, n_real)),
                 balance[m] * rng.uniform(0.7, 1.0), 1, unregistered_device(m),
                 home[m] if rng.random() < 0.5 else foreign(home[m]))
        elif kind == "BURST":
            c, device, ip = payload
            emit(step, "PAYMENT", c, "M", int(rng.integers(0, n_mer)), rng.uniform(1, 400), 1, device, ip)
        elif kind == "STRUCT":
            c, dest, device, ip = payload
            emit(step, "TRANSFER", c, "C", dest, rng.uniform(0.9 * STRUCTURING_LIMIT, STRUCTURING_LIMIT - 1), 1, device, ip)

    def start_ato(step) -> bool:
        for _ in range(25):
            v = int(rng.integers(0, n_real))
            if balance[v] >= 20_000:
                break
        else:
            return False
        mule = int(rng.integers(n_real, n_cust))
        device = unregistered_device(v) if rng.random() < 0.65 else registered_device(v)
        ip = foreign(home[v]) if rng.random() < 0.45 else home[v]
        moved = emit(step, "TRANSFER", v, "C", mule, balance[v] * rng.uniform(0.45, 1.0), 1, device, ip)
        if moved > 0:
            push(step + int(rng.integers(0, 4)), "MULE", mule)
        return moved > 0

    def start_burst(step) -> bool:
        c = int(rng.integers(0, n_real))
        if balance[c] < 500:
            return False
        device = unregistered_device(c) if rng.random() < 0.35 else registered_device(c)
        ip = foreign(home[c]) if rng.random() < 0.3 else home[c]
        for _ in range(int(rng.integers(3, 9))):
            push(step + int(rng.integers(0, 3)), "BURST", (c, device, ip))
        return True

    def start_struct(step) -> bool:
        for _ in range(30):
            c = int(rng.integers(0, n_real))
            if balance[c] >= 3 * STRUCTURING_LIMIT:
                break
        else:
            return False
        dest = int(rng.integers(0, n_real))
        device = registered_device(c) if rng.random() < 0.7 else unregistered_device(c)
        ip = home[c]
        for j in range(int(rng.integers(3, 5))):
            push(step + int(rng.integers(0, 24)), "STRUCT", (c, dest, device, ip))
        return True

    def emit_legit(i, step):
        o = int(slot_cust[i])
        ttype = LEGIT_TYPES[int(slot_type[i])]
        amount = typical[o] * AMOUNT_MULT[ttype] * slot_noise[i]
        u = slot_u[i]
        if ttype in ("TRANSFER", "CASH_OUT") and u[2] < 0.10:   # legitimate large withdrawal / transfer
            amount = balance[o] * (0.5 + 0.45 * u[3])
        if ttype != "CASH_IN" and (balance[o] < max(amount, 50.0)):
            ttype, amount = "CASH_IN", typical[o] * AMOUNT_MULT["CASH_IN"] * slot_noise[i]
        if ttype in ("PAYMENT", "DEBIT", "CASH_IN"):
            dest_kind, d = "M", int(slot_mer[i])
        else:
            dest_kind, d = "C", int(slot_dest[i])
            if d == o:
                d = (d + 1) % n_real
        device = unregistered_device(o) if u[0] < 0.07 else registered_device(o)
        ip = home[o] if u[1] < 0.95 else foreign(home[o])
        emit(step, ttype, o, dest_kind, d, amount, 0, device, ip)

    for i in range(n_slots):
        step = int(steps[i])
        while pending and pending[0][0] <= step:
            _, _, kind, payload = heapq.heappop(pending)
            run_scheduled(step, kind, payload)
        e = slot_event[i]
        started = False
        if e < p_ato:
            started = start_ato(step)
        elif e < p_ato + p_burst:
            started = start_burst(step)
        elif e < p_ato + p_burst + p_struct:
            started = start_struct(step)
        if not started:
            emit_legit(i, step)
        if len(cols["step"]) >= n_rows:
            break

    n = min(n_rows, len(cols["step"]))
    tx = pd.DataFrame({
        "txn_id": np.arange(1, n + 1, dtype=np.int64),
        "step": np.array(cols["step"][:n], dtype=np.int64),
        "type": cols["type"][:n],
        "amount": cols["amount"][:n],
        "name_orig": cols["orig"][:n],
        "old_balance_org": cols["old_o"][:n],
        "new_balance_org": cols["new_o"][:n],
        "name_dest": cols["dest"][:n],
        "old_balance_dest": cols["old_d"][:n],
        "new_balance_dest": cols["new_d"][:n],
        "device_id": cols["device"][:n],
        "ip_country": cols["ip"][:n],
        "is_fraud": np.array(cols["fraud"][:n], dtype=np.int64),
    })
    tx["is_flagged_fraud"] = ((tx["type"] == "TRANSFER") & (tx["amount"] > 200_000)).astype(np.int64)
    tx["txn_ts"] = start + pd.to_timedelta(tx["step"], unit="h") + pd.to_timedelta(rng.integers(0, 60, n), unit="m")
    chan = np.empty(n, dtype=object)
    for t, (opts, p) in CHANNEL_BY_TYPE.items():
        mask = (tx["type"] == t).to_numpy()
        chan[mask] = rng.choice(opts, size=int(mask.sum()), p=p)
    tx["channel"] = chan

    kyc = rng.choice([1, 2, 3], size=n_cust, p=[0.3, 0.5, 0.2])
    tier = np.array([COUNTRY_TIER[c] for c in home])
    segment = np.where(tier == 3, "HIGH", np.where(tier == 2, "MEDIUM", "LOW"))
    customers = pd.DataFrame({
        "customer_id": cust_ids,
        "full_name": [f"{FIRST_NAMES[int(a)]} {LAST_NAMES[int(b)]}" for a, b in
                      zip(rng.integers(0, len(FIRST_NAMES), n_cust), rng.integers(0, len(LAST_NAMES), n_cust))],
        "country_code": home,
        "kyc_level": kyc,
        "risk_segment": segment,
        "onboarded_at": start - pd.to_timedelta(rng.integers(30, 1800, n_cust), unit="D"),
    })
    merchants = pd.DataFrame({
        "merchant_id": mer_ids,
        "merchant_name": [f"Merchant {i + 1}" for i in range(n_mer)],
        "mcc": rng.choice(MCC_CODES, size=n_mer),
        "country_code": rng.choice(codes, size=n_mer, p=probs),
        "merchant_risk_tier": rng.choice([1, 2, 3], size=n_mer, p=[0.7, 0.2, 0.1]),
    })

    reg_rows = []
    for i in range(n_cust):
        reg_rows.append((cust_ids[i], f"D{i}-0"))
        if has_second_device[i]:
            reg_rows.append((cust_ids[i], f"D{i}-1"))
    customer_devices = pd.DataFrame(reg_rows, columns=["customer_id", "device_id"])
    onboarded = customers.set_index("customer_id")["onboarded_at"]
    customer_devices["registered_at"] = customer_devices["customer_id"].map(onboarded)

    used = tx[["device_id", "txn_ts"]].dropna().groupby("device_id")["txn_ts"].min()
    all_devices = sorted(set(customer_devices["device_id"]) | set(used.index))
    devices = pd.DataFrame({"device_id": all_devices})
    devices["os"] = rng.choice(OS_NAMES, size=len(devices))
    devices["first_seen_at"] = devices["device_id"].map(used).fillna(start)

    return {"transactions": tx, "customers": customers, "merchants": merchants,
            "devices": devices, "customer_devices": customer_devices}


PAYSIM_COLUMNS = {
    "step": "step", "type": "type", "amount": "amount", "nameOrig": "name_orig",
    "oldbalanceOrg": "old_balance_org", "newbalanceOrig": "new_balance_org",
    "nameDest": "name_dest", "oldbalanceDest": "old_balance_dest",
    "newbalanceDest": "new_balance_dest", "isFraud": "is_fraud", "isFlaggedFraud": "is_flagged_fraud",
}


def write_csvs(tables: dict[str, pd.DataFrame], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
    inverse = {v: k for k, v in PAYSIM_COLUMNS.items()}
    tables["transactions"][list(inverse)].rename(columns=inverse).to_csv(out_dir / "paysim_format.csv", index=False)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic PaySim-style data")
    ap.add_argument("--rows", type=int, default=200_000)
    ap.add_argument("--fraud-rate", type=float, default=0.01)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path("data/raw/synthetic"))
    a = ap.parse_args()
    tables = generate_dataset(a.rows, a.fraud_rate, a.seed)
    write_csvs(tables, a.out)
    tx = tables["transactions"]
    print(f"wrote {len(tx):,} transactions to {a.out} (fraud rate {tx['is_fraud'].mean():.2%})")


if __name__ == "__main__":
    main()
