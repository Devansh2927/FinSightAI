import numpy as np

from src.ingestion.generate_data import generate_dataset


def test_shape_and_reproducibility():
    a = generate_dataset(3000, 0.03, seed=7)["transactions"]
    b = generate_dataset(3000, 0.03, seed=7)["transactions"]
    assert len(a) == 3000
    assert a.equals(b)


def test_fraud_rate_is_close_to_target():
    tx = generate_dataset(20_000, 0.02, seed=1)["transactions"]
    assert 0.010 < tx["is_fraud"].mean() < 0.035


def test_balances_never_negative_and_consistent():
    tx = generate_dataset(5000, 0.03, seed=2)["transactions"]
    assert (tx["new_balance_org"] >= -1e-6).all()
    debit = tx["type"] != "CASH_IN"
    expected = np.where(debit, tx["old_balance_org"] - tx["amount"], tx["old_balance_org"] + tx["amount"])
    assert np.allclose(expected, tx["new_balance_org"], atol=0.02)


def test_time_is_monotonic_and_in_range():
    tx = generate_dataset(5000, 0.03, seed=3)["transactions"]
    assert tx["step"].is_monotonic_increasing
    assert tx["step"].between(0, 742).all()


def test_customers_repeat_and_references_resolve():
    t = generate_dataset(6000, 0.03, seed=4)
    tx = t["transactions"]
    assert tx["name_orig"].value_counts().max() > 5
    assert set(tx["name_orig"]) <= set(t["customers"]["customer_id"])
    merchants = set(t["merchants"]["merchant_id"])
    assert {d for d in tx["name_dest"] if d.startswith("M")} <= merchants


def test_hard_negatives_exist():
    """Some legitimate transactions look suspicious, so the task is not trivial."""
    t = generate_dataset(20_000, 0.02, seed=5)
    tx = t["transactions"]
    registered = set(zip(t["customer_devices"]["customer_id"], t["customer_devices"]["device_id"]))
    legit_new_device = [(o, d) not in registered for o, d in zip(tx["name_orig"], tx["device_id"])]
    assert (np.array(legit_new_device) & (tx["is_fraud"].to_numpy() == 0)).sum() > 100
