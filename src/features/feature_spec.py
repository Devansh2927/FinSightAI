"""Single source of truth for feature names, so the batch pipeline, the database
schema, the model and the live API can never disagree about column order."""
from __future__ import annotations

TYPES = ["TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]

# Raw transaction columns the feature builder needs.
BASE_COLUMNS = [
    "step", "type", "amount", "name_orig", "old_balance_org", "new_balance_org",
    "name_dest", "old_balance_dest", "new_balance_dest",
]

# Customer-history columns: computed with window maths in batch, with SQL online.
HISTORY_COLUMNS = [
    "prior_txn_count", "txn_count_1h", "txn_count_24h", "amount_sum_24h",
    "hours_since_prev", "prior_amount_mean", "prior_amount_std",
    "is_new_beneficiary", "is_new_device", "is_foreign_ip",
]

FEATURE_COLUMNS = [
    "amount_log",
    "type_transfer", "type_cash_out", "type_payment", "type_cash_in", "type_debit",
    "balance_drain_ratio", "orig_balance_error", "dest_balance_error",
    "orig_zero_after", "dest_old_zero", "is_dest_merchant",
    "is_exact_drain", "orig_old_zero", "amount_exceeds_balance", "dest_books_balance", "dest_new_zero",
    "hour_of_day", "is_night",
    "prior_txn_count", "txn_count_1h", "txn_count_24h", "amount_sum_24h_log",
    "hours_since_prev", "amount_zscore",
    "is_new_beneficiary", "is_new_device", "is_foreign_ip",
]

# Subset used to group transactions by behaviour (K-Means).
CLUSTER_FEATURES = [
    "amount_log", "balance_drain_ratio", "hour_of_day", "txn_count_24h",
    "amount_zscore", "is_new_beneficiary",
    "type_transfer", "type_cash_out", "type_payment", "type_cash_in",
]

FEATURE_LABELS = {
    "amount_log": "transaction amount",
    "balance_drain_ratio": "share of balance moved",
    "orig_balance_error": "sender balance mismatch",
    "dest_balance_error": "receiver balance mismatch",
    "orig_zero_after": "sender left with zero balance",
    "dest_old_zero": "receiver account was empty",
    "is_dest_merchant": "merchant receiver",
    "is_exact_drain": "moved exactly the whole balance",
    "orig_old_zero": "sender balance was already zero",
    "amount_exceeds_balance": "amount larger than sender balance",
    "dest_books_balance": "receiver balance rose by exactly the amount",
    "dest_new_zero": "receiver balance recorded as zero afterwards",
    "hour_of_day": "time of day",
    "is_night": "night-time activity",
    "prior_txn_count": "account history length",
    "txn_count_1h": "transactions in the same hour",
    "txn_count_24h": "transactions in 24 hours",
    "amount_sum_24h_log": "value moved in 24 hours",
    "hours_since_prev": "time since previous transaction",
    "amount_zscore": "amount vs customer's own history",
    "is_new_beneficiary": "first payment to this receiver",
    "is_new_device": "unregistered device",
    "is_foreign_ip": "login from outside home country",
    "type_transfer": "transfer type",
    "type_cash_out": "cash-out type",
    "type_payment": "payment type",
    "type_cash_in": "cash-in type",
    "type_debit": "debit type",
}

NO_HISTORY_HOURS = 744.0      # hours_since_prev when an account has no earlier transaction
WINDOW_24H = 23               # PaySim steps are hours: a 24-hour window is step-23 .. step
STRUCTURING_LIMIT = 50_000.0  # reporting threshold used by the structuring rule
MAX_STEP = 9_999              # window maths packs (account, step) into one integer key
