import numpy as np
import pandas as pd
import pytest

from backend.services.fraud_service import fetch_history
from src.features.build_features import build_features, compute_history_features, online_features
from src.features.feature_spec import FEATURE_COLUMNS, WINDOW_24H
from src.ingestion.generate_data import generate_dataset


def test_history_matches_brute_force():
    t = generate_dataset(3000, 0.03, seed=3)
    tx = t["transactions"]
    h = compute_history_features(tx, t["customers"], t["customer_devices"])
    home = t["customers"].set_index("customer_id")["country_code"]
    registered = set(zip(t["customer_devices"]["customer_id"], t["customer_devices"]["device_id"]))
    rng = np.random.default_rng(0)
    for i in rng.choice(len(tx), 250, replace=False):
        r = tx.iloc[i]
        prior = tx[(tx.name_orig == r.name_orig) & ((tx.step < r.step) | ((tx.step == r.step) & (tx.txn_id < r.txn_id)))]
        window = prior[prior.step >= r.step - WINDOW_24H]
        expected = {
            "prior_txn_count": len(prior),
            "txn_count_1h": int((prior.step == r.step).sum()),
            "txn_count_24h": len(window),
            "amount_sum_24h": window.amount.sum(),
            "hours_since_prev": (r.step - prior.step.max()) if len(prior) else 744,
            "prior_amount_mean": prior.amount.mean() if len(prior) else 0.0,
            "is_new_beneficiary": float(not (prior.name_dest == r.name_dest).any()),
            "is_new_device": float((r.name_orig, r.device_id) not in registered),
            "is_foreign_ip": float(r.ip_country != home[r.name_orig]),
        }
        for col, value in expected.items():
            assert h.loc[i, col] == pytest.approx(value, rel=1e-6, abs=1e-6), (i, col)


def test_feature_matrix_is_complete():
    t = generate_dataset(2000, 0.03, seed=9)
    f = build_features(t["transactions"], t["customers"], t["customer_devices"])
    assert list(f.columns) == FEATURE_COLUMNS
    assert len(f) == 2000 and not f.isna().any().any()


def test_no_future_leakage():
    """Changing a later transaction must not change an earlier one's features."""
    t = generate_dataset(2000, 0.03, seed=11)
    tx = t["transactions"]
    base = build_features(tx, t["customers"], t["customer_devices"])
    tx2 = tx.copy()
    tx2.loc[len(tx2) - 1, "amount"] *= 50
    changed = build_features(tx2, t["customers"], t["customer_devices"])
    # allclose, not equals: global cumulative sums shift by ~1e-13 of float rounding
    assert np.allclose(base.iloc[:-1].to_numpy(), changed.iloc[:-1].to_numpy(), rtol=1e-9, atol=1e-9)


def test_batch_and_online_features_agree(db):
    """The live API (SQL history) must compute the same features as the batch pipeline."""
    sample = db.fetch_all("SELECT * FROM transactions ORDER BY txn_id LIMIT 1 OFFSET 6000") + \
        db.fetch_all("SELECT * FROM transactions WHERE is_fraud = 1 ORDER BY txn_id LIMIT 40") + \
        db.fetch_all("SELECT * FROM transactions ORDER BY txn_id DESC LIMIT 40")
    assert len(sample) > 50
    for tx in sample:
        history, known = fetch_history(db, tx)
        assert known
        online = online_features(tx, history).iloc[0]
        stored = db.fetch_one("SELECT * FROM txn_features WHERE txn_id = :i", {"i": tx["txn_id"]})
        for col in FEATURE_COLUMNS:
            assert online[col] == pytest.approx(stored[col], rel=1e-5, abs=1e-5), (tx["txn_id"], col)
