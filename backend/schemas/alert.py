from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

InvestigationStatus = Literal["OPEN", "IN_PROGRESS", "ESCALATED", "CLOSED"]
Decision = Literal["CONFIRMED_FRAUD", "FALSE_POSITIVE", "ESCALATED"]


class InvestigationCreate(BaseModel):
    alert_id: int = Field(gt=0)
    assigned_to: str | None = Field(default=None, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)


class InvestigationUpdate(BaseModel):
    status: InvestigationStatus | None = None
    decision: Decision | None = None
    notes: str | None = Field(default=None, max_length=2000)
    assigned_to: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if not any(v is not None for v in (self.status, self.decision, self.notes, self.assigned_to)):
            raise ValueError("Provide at least one field to update")
        return self
