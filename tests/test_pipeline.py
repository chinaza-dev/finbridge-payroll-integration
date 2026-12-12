from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from finbridge.delivery import IdempotentDelivery, TransientError
from finbridge.main import InMemoryLedgerSink, create_app
from finbridge.models import PayrollRecord
from finbridge.transform import to_ledger_entries

VALID = {
    "employee_id": "EMP-00042",
    "cost_center": " ops01 ",
    "pay_period_start": "2025-03-01",
    "pay_period_end": "2025-03-15",
    "frequency": "biweekly",
    "gross_pay": "3200.00",
    "deductions": "850.50",
    "benefits_employer": "210.00",
}


def test_valid_record_is_normalised():
    record = PayrollRecord.model_validate(VALID)
    assert record.cost_center == "OPS01"
    assert record.net_pay == Decimal("2349.50")


@pytest.mark.parametrize("field,value", [
    ("employee_id", "42"),
    ("deductions", "9999.00"),
    ("pay_period_end", "2025-02-01"),
    ("currency", "cad"),
])
def test_invalid_records_are_rejected(field, value):
    with pytest.raises(ValidationError):
        PayrollRecord.model_validate({**VALID, field: value})


def test_ledger_entries_balance():
    entries = to_ledger_entries(PayrollRecord.model_validate(VALID))
    assert sum(e.debit for e in entries) == sum(e.credit for e in entries) == Decimal("3410.00")
    assert {e.reference for e in entries} == {"EMP-00042-2025-03-15"}


class FlakySink:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def post(self, key, entries):
        self.calls += 1
        if self.calls <= self.failures:
            raise TransientError("503 from finance API")


def test_delivery_retries_transient_errors_with_backoff():
    delays = []
    sink = FlakySink(failures=2)
    result = IdempotentDelivery(sink, sleep=delays.append).deliver("k1", [])
    assert result.status == "delivered" and result.attempts == 3
    assert delays == [0.5, 1.0]


def test_delivery_gives_up_after_max_attempts():
    result = IdempotentDelivery(FlakySink(failures=10), max_attempts=3, sleep=lambda _: None).deliver("k1", [])
    assert result.status == "failed" and result.attempts == 3


def test_delivery_is_idempotent():
    sink = FlakySink(failures=0)
    delivery = IdempotentDelivery(sink)
    delivery.deliver("k1", [])
    assert delivery.deliver("k1", []).status == "duplicate"
    assert sink.calls == 1


def test_sync_endpoint_reports_summary():
    sink = InMemoryLedgerSink()
    client = TestClient(create_app(sink))
    bad = {**VALID, "employee_id": "bad"}

    body = client.post("/v1/payroll/sync", json=[VALID, VALID, bad]).json()

    assert body["summary"] == {"received": 3, "delivered": 1, "duplicates": 1, "failed": 0, "rejected": 1}
    assert body["rejected"][0]["index"] == 2
    assert list(sink.posted) == ["EMP-00042:2025-03-15"]
