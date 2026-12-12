# FinBridge — HR & Payroll Integration Engine

Middleware that takes pay-run exports from an HR system (e.g. Workday), validates them, turns them into balanced double-entry journal lines and delivers them to a downstream finance system — safely, exactly once, with a full audit trail.

This is a personal reference implementation of an integration pattern I have built on client projects; it contains no client code or data.

## What it does

1. **Validate** each record with Pydantic: employee ID format, cost centre, pay-period order, deductions not exceeding gross pay, ISO currency code.
2. **Transform** valid records into journal lines (salaries, benefits, net pay payable, deductions payable) and check that debits equal credits.
3. **Deliver** each journal batch with an idempotency key (`employee_id:pay_period_end`). Re-sent records are reported as duplicates instead of double-posting; transient failures are retried with exponential backoff.
4. **Audit** every rejection, delivery and batch summary as structured JSON logs.

## Tech stack

Python 3.11+ · FastAPI · Pydantic v2 · pytest · GitHub Actions

## Run it

```bash
pip install -r requirements.txt
uvicorn finbridge.main:app --reload
```

```bash
curl -X POST localhost:8000/v1/payroll/sync -H 'Content-Type: application/json' -d '[{
  "employee_id": "EMP-00042", "cost_center": "OPS01",
  "pay_period_start": "2025-03-01", "pay_period_end": "2025-03-15",
  "frequency": "biweekly", "gross_pay": "3200.00", "deductions": "850.50"
}]'
```

Response:

```json
{"summary": {"received": 1, "delivered": 1, "duplicates": 0, "failed": 0, "rejected": 0}, "results": [...], "rejected": []}
```

## Project layout

| Path | Purpose |
|---|---|
| `finbridge/models.py` | Input and ledger schemas with validation rules |
| `finbridge/transform.py` | Record → balanced journal lines |
| `finbridge/delivery.py` | Idempotent delivery with retry and backoff |
| `finbridge/audit.py` | JSON audit events |
| `finbridge/main.py` | FastAPI app |
| `tests/` | Unit and API tests |

## Tests

```bash
pytest -q
```
