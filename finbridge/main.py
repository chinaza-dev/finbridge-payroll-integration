"""FastAPI entry point: validate -> transform -> deliver -> audit."""
from typing import Any

from fastapi import FastAPI
from pydantic import ValidationError

from .audit import audit
from .delivery import IdempotentDelivery, LedgerSink
from .models import LedgerEntry, PayrollRecord
from .transform import to_ledger_entries


class InMemoryLedgerSink:
    """Stand-in for the finance system API; swap for an HTTP client in production."""

    def __init__(self) -> None:
        self.posted: dict[str, list[LedgerEntry]] = {}

    def post(self, idempotency_key: str, entries: list[LedgerEntry]) -> None:
        self.posted[idempotency_key] = entries


def create_app(sink: LedgerSink | None = None) -> FastAPI:
    app = FastAPI(title="FinBridge", version="0.1.0")
    delivery = IdempotentDelivery(sink or InMemoryLedgerSink())

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/payroll/sync")
    def sync(batch: list[dict[str, Any]]) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []

        for index, raw in enumerate(batch):
            try:
                record = PayrollRecord.model_validate(raw)
            except ValidationError as exc:
                errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
                rejected.append({"index": index, "errors": errors})
                audit("record_rejected", index=index, errors=errors)
                continue

            key = f"{record.employee_id}:{record.pay_period_end.isoformat()}"
            outcome = delivery.deliver(key, to_ledger_entries(record))
            audit("record_processed", key=key, status=outcome.status, attempts=outcome.attempts)
            results.append(vars(outcome))

        summary = {
            "received": len(batch),
            "delivered": sum(r["status"] == "delivered" for r in results),
            "duplicates": sum(r["status"] == "duplicate" for r in results),
            "failed": sum(r["status"] == "failed" for r in results),
            "rejected": len(rejected),
        }
        audit("batch_completed", **summary)
        return {"summary": summary, "results": results, "rejected": rejected}

    return app


app = create_app()
