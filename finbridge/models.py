"""Schemas for records exported by the HR system and entries sent to finance."""
from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class PayFrequency(str, Enum):
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"


class PayrollRecord(BaseModel):
    """One employee pay run as exported from the HRIS."""

    employee_id: str = Field(pattern=r"^EMP-\d{5}$")
    cost_center: str = Field(min_length=3, max_length=10)
    pay_period_start: date
    pay_period_end: date
    frequency: PayFrequency
    gross_pay: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    deductions: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    benefits_employer: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    currency: str = Field(default="CAD", pattern=r"^[A-Z]{3}$")

    @field_validator("cost_center")
    @classmethod
    def normalise_cost_center(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def check_period_and_amounts(self) -> "PayrollRecord":
        if self.pay_period_end < self.pay_period_start:
            raise ValueError("pay_period_end is before pay_period_start")
        if self.deductions > self.gross_pay:
            raise ValueError("deductions exceed gross_pay")
        return self

    @property
    def net_pay(self) -> Decimal:
        return self.gross_pay - self.deductions


class LedgerEntry(BaseModel):
    """Journal line expected by the downstream finance system."""

    reference: str
    account: str
    cost_center: str
    posting_date: date
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    currency: str
