import numpy as np
import pandas as pd

from src.detection.risk_engine import BAND_CUTS, band_for, score_frame
from src.detection.rules import RULES, evaluate_rules
from src.features.build_features import empty_history, online_features


def _row(**over):
    tx = dict(step=100, type="TRANSFER", amount=1000.0, name_orig="C1", old_balance_org=50_000.0,
              new_balance_org=49_000.0, name_dest="C2", old_balance_dest=0.0, new_balance_dest=1000.0)
    hist = empty_history()
    hist.update(over.pop("hist", {}))
    tx.update(over)
    return online_features(tx, hist)


def test_band_boundaries():
    scores = np.array([0, 29.99, 30, 54.99, 55, 79.99, 80, 100])
    assert list(band_for(scores)) == ["LOW", "LOW", "MEDIUM", "MEDIUM", "HIGH", "HIGH", "CRITICAL", "CRITICAL"]
    assert BAND_CUTS["MEDIUM"] < BAND_CUTS["HIGH"] < BAND_CUTS["CRITICAL"]


def test_rule_weights_are_sane():
    assert all(0 < r.weight <= 1 for r in RULES)
    assert len({r.code for r in RULES}) == len(RULES)


def test_account_drain_rule_fires():
    f = _row(amount=48_000.0, new_balance_org=2_000.0)
    score, fired = evaluate_rules(f)
    assert "ACCOUNT_DRAIN" in fired[0] and score[0] > 0


def test_velocity_rule_fires():
    f = _row(type="PAYMENT", amount=30.0, name_dest="M1", hist={"txn_count_1h": 5.0})
    assert "VELOCITY_BURST" in evaluate_rules(f)[1][0]


def test_structuring_rule_fires():
    f = _row(amount=48_500.0, old_balance_org=300_000.0, new_balance_org=251_500.0, hist={"txn_count_24h": 2.0})
    assert "STRUCTURING_PATTERN" in evaluate_rules(f)[1][0]


def test_quiet_transaction_fires_no_rules():
    score, fired = evaluate_rules(_row())
    assert score[0] == 0 and fired[0] == []


def test_risky_scores_above_normal(artifact):
    normal = _row(type="PAYMENT", amount=400.0, name_dest="M1", old_balance_org=40_000.0, new_balance_org=39_600.0)
    risky = _row(amount=185_000.0, old_balance_org=190_000.0, new_balance_org=5_000.0,
                 hist={"is_new_device": 1.0, "is_foreign_ip": 1.0, "is_new_beneficiary": 1.0,
                       "prior_txn_count": 20.0, "prior_amount_mean": 3000.0, "prior_amount_std": 1500.0})
    both = pd.concat([normal, risky], ignore_index=True)
    res = score_frame(both, artifact)
    assert res.loc[1, "risk_score"] > res.loc[0, "risk_score"] + 30
    assert res.loc[0, "risk_band"] == "LOW"
    assert res.loc[1, "risk_band"] != "LOW"
    assert res.loc[1, "reason_codes"]


def test_scores_stay_in_range(artifact):
    from src.features.feature_spec import FEATURE_COLUMNS
    rng = np.random.default_rng(0)
    junk = pd.DataFrame(rng.normal(0, 50, (200, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    junk["amount_log"] = np.abs(junk["amount_log"])
    res = score_frame(junk, artifact)
    assert res["risk_score"].between(0, 100).all()
    assert res["fraud_probability"].between(0, 1).all()


def test_model_beats_rules_only_on_held_out_period(env):
    m = env["result"]["metrics"]["test"]
    assert m["ensemble_calibrated"]["average_precision"] > m["rules_only_baseline"]["average_precision"]
