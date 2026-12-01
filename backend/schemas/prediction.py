from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TxnType = Literal["TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]


class PredictRequest(BaseModel):
    """A transaction to score. Optional context fields allow what-if analysis."""

    type: TxnType
    amount: float = Field(gt=0, le=1e10)
    old_balance_org: float = Field(ge=0, description="Sender balance before the transaction")
    new_balance_org: float | None = Field(default=None, ge=0, description="Defaults to old balance -/+ amount")
    name_orig: str | None = Field(default=None, max_length=20, description="Sender id; enables history features")
    name_dest: str | None = Field(default=None, max_length=20, description="Receiver id (C... or M...)")
    old_balance_dest: float = Field(default=0, ge=0)
    new_balance_dest: float | None = Field(default=None, ge=0)
    step: int | None = Field(default=None, ge=0, le=9999, description="Hour index; defaults to the latest step")
    device_id: str | None = Field(default=None, max_length=40)
    ip_country: str | None = Field(default=None, min_length=2, max_length=2)
    txn_count_1h: int | None = Field(default=None, ge=0, description="Override: earlier transactions this hour")
    txn_count_24h: int | None = Field(default=None, ge=0, description="Override: earlier transactions in 24 hours")
    is_new_device: bool | None = None
    is_foreign_ip: bool | None = None
    is_new_beneficiary: bool | None = None
    amount_zscore: float | None = Field(default=None, ge=-10, le=10)

    model_config = {"json_schema_extra": {"example": {
        "type": "TRANSFER", "amount": 182000, "old_balance_org": 190000,
        "name_dest": "C1000000007", "is_new_device": True, "is_foreign_ip": True,
        "is_new_beneficiary": True, "amount_zscore": 6.0}}}


class PredictResponse(BaseModel):
    fraud_probability: float
    anomaly_score: float
    rule_score: float
    risk_score: float
    risk_band: str
    cluster_id: int
    is_alert: bool
    model_flag: bool
    reasons: list[str]
    reason_codes: list[str]
    customer_known: bool
    features: dict[str, float]
