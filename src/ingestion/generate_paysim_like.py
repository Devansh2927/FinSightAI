"""Large, PaySim-shaped synthetic data (millions of rows).

Unlike `generate_data.py` (which invents customers, devices and IP countries), this generator
reproduces the *structure of the real PaySim file* and nothing else, so a model trained on it
sees the same 11 columns and the same kinds of patterns as a model trained on the Kaggle file.

Calibrated on a real 2,119-row PaySim excerpt (see `docs/SYNTHETIC_DATA.md` for the numbers):
  * amounts per transaction type are log-normal, with parameters fitted to the excerpt
  * sender balances are drawn independently of the amount, so most legitimate CASH_OUT and
    TRANSFER rows are "overdrafts" (balance 0 or below the amount, new balance clipped to 0)
  * destination balances are inconsistent for most rows (new balance is rarely old + amount)
  * fraud exists only in TRANSFER and CASH_OUT; the typical case is a TRANSFER that moves an
    account's whole balance to a mule, followed in the same hour by a CASH_OUT of the same amount
  * fraud events arrive at a roughly constant rate per hour, legitimate volume follows a daily cycle
  * `isFlaggedFraud` is PaySim's own crude rule and is almost never set

Hard cases are included on purpose (legitimate accounts that withdraw everything, fraud that
only partly drains an account, fraud whose destination books balance), so that detection
is not trivially perfect. Numbers measured on this data show the pipeline works; they
are not a promise about real transactions.

    python -m src.ingestion.generate_paysim_like --rows 3500000 --out data/raw/paysim_synthetic.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.ingestion.generate_data import PAYSIM_COLUMNS

N_STEPS = 743
TYPES = ["CASH_OUT", "PAYMENT", "CASH_IN", "TRANSFER", "DEBIT"]
# Overall PaySim type mix (from the published description of the full file).
TYPE_P = np.array([0.352, 0.338, 0.220, 0.084, 0.0065])
TYPE_P = TYPE_P / TYPE_P.sum()

# (mean, sd) of log(amount), fitted on the real excerpt.
LOG_AMOUNT = {"CASH_IN": (11.53, 1.15), "CASH_OUT": (11.58, 1.11), "DEBIT": (8.13, 0.87),
              "PAYMENT": (8.25, 1.13), "TRANSFER": (12.34, 1.39)}
# P(sender balance is 0) and (mean, sd) of log(balance) otherwise, fitted on the excerpt.
SENDER_BAL = {"CASH_IN": (0.006, 14.66, 1.67), "CASH_OUT": (0.74, 10.49, 2.12), "DEBIT": (0.008, 9.98, 1.76),
              "PAYMENT": (0.16, 10.07, 2.14), "TRANSFER": (0.63, 10.42, 2.59)}
DEST_BAL_LOG = {"CASH_IN": (13.09, 1.68), "CASH_OUT": (12.92, 1.68), "DEBIT": (10.83, 1.77),
                "TRANSFER": (12.89, 2.2)}
HOUR_WEIGHTS = np.array([1, 1, 1, 1, 1, 2, 3, 5, 7, 8, 8, 8, 8, 8, 8, 8, 8, 9, 9, 9, 8, 6, 4, 2], dtype=float)

P_PAIRED, P_LONE_CASHOUT = 0.86, 0.11            # remaining 3% are lone fraudulent TRANSFERs
P_LEGIT_FULL_WITHDRAWAL = 0.013                  # share of legitimate TRANSFER/CASH_OUT rows with a balance that empty it exactly (hard negative)
P_FRAUD_PARTIAL_DRAIN = 0.07                     # fraud that leaves some balance (hard positive)
P_FRAUD_AT_CAP = 0.03                            # PaySim caps single transactions at 10,000,000
AMOUNT_CAP = 10_000_000.0


def _lognormal(rng, mean, sd, n):
    return np.exp(rng.normal(mean, sd, n))


def _legit_rows(rng: np.random.Generator, n: int) -> dict[str, np.ndarray]:
    ttype = rng.choice(TYPES, size=n, p=TYPE_P)
    amount = np.zeros(n)
    old_o = np.zeros(n)
    for t in TYPES:
        m = ttype == t
        k = int(m.sum())
        if not k:
            continue
        amount[m] = _lognormal(rng, *LOG_AMOUNT[t], k)
        p0, mu, sd = SENDER_BAL[t]
        bal = _lognormal(rng, mu, sd, k)
        bal[rng.random(k) < p0] = 0.0
        old_o[m] = np.round(bal, 2)
    amount = np.round(np.clip(amount, 1.0, AMOUNT_CAP), 2)

    # Hard negatives: a customer legitimately moves or withdraws the whole balance.
    out_types = np.isin(ttype, ["TRANSFER", "CASH_OUT"])
    full = out_types & (old_o > 0) & (rng.random(n) < P_LEGIT_FULL_WITHDRAWAL)
    amount[full] = old_o[full]

    is_in = ttype == "CASH_IN"
    new_o = np.where(is_in, old_o + amount, np.maximum(old_o - amount, 0.0))
    new_o = np.round(new_o, 2)

    old_d = np.zeros(n)
    new_d = np.zeros(n)
    for t, (mu, sd) in DEST_BAL_LOG.items():
        m = ttype == t
        k = int(m.sum())
        if not k:
            continue
        od = np.round(_lognormal(rng, mu, sd, k), 2)
        od[rng.random(k) < 0.03] = 0.0
        am = amount[m]
        if t == "CASH_IN":
            nd = np.maximum(od - am, 0.0)                      # agent balance goes down
        else:
            u = rng.random(k)
            nd = np.where(u < 0.45, 0.0,                       # receiver balance not updated
                 np.where(u < 0.47, od + am,                   # books balance (rare in PaySim)
                          od + am * rng.uniform(0.0, 1.6, k)))  # inconsistent
        old_d[m], new_d[m] = od, np.round(nd, 2)
    return {"type": ttype, "amount": amount, "old_o": old_o, "new_o": new_o, "old_d": old_d, "new_d": new_d,
            "fraud": np.zeros(n, dtype=np.int8)}


def _fraud_amounts(rng: np.random.Generator, k: int) -> np.ndarray:
    small = rng.random(k) < 0.35
    amt = np.where(small, _lognormal(rng, 8.5, 1.4, k), _lognormal(rng, 12.4, 1.2, k))
    amt = np.clip(np.round(amt, 2), 100.0, AMOUNT_CAP)
    amt[rng.random(k) < P_FRAUD_AT_CAP] = AMOUNT_CAP
    return amt


def _fraud_rows(rng: np.random.Generator, n_target_rows: int):
    """Returns (steps, columns dict). Pairs are emitted as TRANSFER then CASH_OUT of the same amount."""
    # expected rows per event = 2*0.86 + 1*0.14
    n_events = max(1, int(round(n_target_rows / (2 * P_PAIRED + (1 - P_PAIRED)))))
    kind = rng.choice(["pair", "lone_out", "lone_tr"], size=n_events,
                      p=[P_PAIRED, P_LONE_CASHOUT, 1 - P_PAIRED - P_LONE_CASHOUT])
    step = rng.integers(1, N_STEPS + 1, n_events)            # constant fraud rate per hour
    amount = _fraud_amounts(rng, n_events)

    # --- TRANSFER legs (pairs and lone transfers): whole balance moved to a mule ---
    tr = np.flatnonzero((kind == "pair") | (kind == "lone_tr"))
    k = len(tr)
    t_amt = amount[tr]
    t_old = t_amt.copy()
    partial = rng.random(k) < P_FRAUD_PARTIAL_DRAIN
    t_old[partial] = np.round(t_amt[partial] / rng.uniform(0.55, 0.97, int(partial.sum())), 2)
    t_new = np.round(t_old - t_amt, 2)
    t_od = np.where(rng.random(k) < 0.05, np.round(_lognormal(rng, 9.0, 1.5, k), 2), 0.0)
    t_nd = np.where(t_od > 0, t_od + t_amt, 0.0)             # almost always 0 -> 0, as in PaySim
    transfers = {"step": step[tr], "type": np.full(k, "TRANSFER"), "amount": t_amt, "old_o": t_old,
                 "new_o": t_new, "old_d": t_od, "new_d": np.round(t_nd, 2)}

    # --- CASH_OUT legs: the mule empties the account (pairs), or a lone cash-out ---
    co = np.flatnonzero((kind == "pair") | (kind == "lone_out"))
    k2 = len(co)
    c_amt = amount[co]
    is_pair = kind[co] == "pair"
    c_old = np.where(is_pair, c_amt, 0.0)
    lone = ~is_pair
    # lone cash-outs: half hit an empty sender balance, half exceed a small balance (as in the excerpt)
    small_bal = lone & (rng.random(k2) < 0.5)
    c_old[small_bal] = np.round(c_amt[small_bal] * rng.uniform(0.01, 0.5, int(small_bal.sum())), 2)
    c_new = np.round(np.where(is_pair, c_old - c_amt, 0.0), 2)
    c_od = np.where(rng.random(k2) < 0.3, 0.0, np.round(_lognormal(rng, 9.6, 1.8, k2), 2))
    u = rng.random(k2)
    c_nd = np.where(u < 0.55, c_od + c_amt, np.where(u < 0.70, 0.0, c_od + c_amt * rng.uniform(0.05, 1.0, k2)))
    cashouts = {"step": step[co], "type": np.full(k2, "CASH_OUT"), "amount": c_amt, "old_o": c_old,
                "new_o": c_new, "old_d": c_od, "new_d": np.round(c_nd, 2)}

    out = {key: np.concatenate([transfers[key], cashouts[key]]) for key in transfers}
    return out


def generate_paysim_like(n_rows: int = 3_500_000, fraud_rate: float = 0.0013, seed: int = 42) -> pd.DataFrame:
    """Return a DataFrame with the *real PaySim column names* (step, type, amount, nameOrig, ...)."""
    rng = np.random.default_rng(seed)
    n_fraud_target = int(round(n_rows * fraud_rate))
    n_legit = n_rows - n_fraud_target

    legit = _legit_rows(rng, n_legit)
    # legitimate volume follows a daily cycle and is somewhat heavier early in the month
    hour_w = np.tile(HOUR_WEIGHTS, N_STEPS // 24 + 1)[:N_STEPS] * np.linspace(1.3, 0.6, N_STEPS)
    l_step = rng.choice(np.arange(1, N_STEPS + 1), size=n_legit, p=hour_w / hour_w.sum())

    fr = _fraud_rows(rng, n_fraud_target)
    n_fr = len(fr["step"])

    step = np.concatenate([l_step, fr["step"]]).astype(np.int32)
    ttype = np.concatenate([legit["type"], fr["type"]])
    amount = np.concatenate([legit["amount"], fr["amount"]])
    old_o = np.concatenate([legit["old_o"], fr["old_o"]])
    new_o = np.concatenate([legit["new_o"], fr["new_o"]])
    old_d = np.concatenate([legit["old_d"], fr["old_d"]])
    new_d = np.concatenate([legit["new_d"], fr["new_d"]])
    is_fraud = np.concatenate([np.zeros(n_legit, np.int8), np.ones(n_fr, np.int8)])
    n = len(step)

    # Account names. Senders are almost all unique (as in PaySim); receivers repeat.
    orig_ids = rng.integers(1, 2_000_000_000, n)
    # note: in real PaySim the two legs of a fraud pair do NOT share an account name, so none is shared here
    nonpay = ttype != "PAYMENT"
    c_pool = rng.choice(2_000_000_000, size=max(int(0.55 * nonpay.sum()), 1000), replace=False) + 1
    m_pool = rng.choice(2_000_000_000, size=max(int(0.5 * (~nonpay).sum()), 1000), replace=False) + 1
    dest_ids = np.where(nonpay, c_pool[rng.integers(0, len(c_pool), n)], m_pool[rng.integers(0, len(m_pool), n)])
    name_orig = "C" + pd.Series(orig_ids).astype(str)
    name_dest = pd.Series(np.where(nonpay, "C", "M")) + pd.Series(dest_ids).astype(str)
    # flagged by PaySim's own crude rule: only a sliver of very large fraudulent transfers
    flagged = ((ttype == "TRANSFER") & (amount > 200_000) & (is_fraud == 1) & (rng.random(n) < 0.01)).astype(np.int8)

    df = pd.DataFrame({
        "step": step, "type": ttype, "amount": amount, "nameOrig": name_orig,
        "oldbalanceOrg": old_o, "newbalanceOrig": new_o, "nameDest": name_dest,
        "oldbalanceDest": old_d, "newbalanceDest": new_d, "isFraud": is_fraud, "isFlaggedFraud": flagged,
    })
    # order by hour; rows inside an hour in random order
    order = np.lexsort((rng.random(n), step))
    return df.iloc[order].reset_index(drop=True)


def to_platform_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename PaySim columns to the platform's snake_case names."""
    return df.rename(columns=PAYSIM_COLUMNS)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a large PaySim-shaped synthetic file")
    ap.add_argument("--rows", type=int, default=3_500_000)
    ap.add_argument("--fraud-rate", type=float, default=0.0013)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path("data/raw/paysim_synthetic.csv"))
    a = ap.parse_args()
    df = generate_paysim_like(a.rows, a.fraud_rate, a.seed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    print(f"wrote {len(df):,} rows to {a.out}  fraud {int(df.isFraud.sum()):,} ({df.isFraud.mean():.3%})")


if __name__ == "__main__":
    main()
