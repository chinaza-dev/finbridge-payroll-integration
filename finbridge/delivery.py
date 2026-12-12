"""Idempotent delivery of journal batches with bounded exponential-backoff retries."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .models import LedgerEntry


class TransientError(Exception):
    """Raised by a sink for failures that are safe to retry (timeouts, 5xx)."""


class LedgerSink(Protocol):
    def post(self, idempotency_key: str, entries: list[LedgerEntry]) -> None: ...


@dataclass
class DeliveryResult:
    key: str
    status: str  # "delivered" | "duplicate" | "failed"
    attempts: int
    error: str | None = None


@dataclass
class IdempotentDelivery:
    sink: LedgerSink
    max_attempts: int = 4
    base_delay: float = 0.5
    sleep: Callable[[float], None] = time.sleep
    _delivered: set[str] = field(default_factory=set)

    def deliver(self, key: str, entries: list[LedgerEntry]) -> DeliveryResult:
        if key in self._delivered:
            return DeliveryResult(key, "duplicate", attempts=0)

        for attempt in range(1, self.max_attempts + 1):
            try:
                self.sink.post(key, entries)
            except TransientError as exc:
                if attempt == self.max_attempts:
                    return DeliveryResult(key, "failed", attempt, str(exc))
                self.sleep(self.base_delay * 2 ** (attempt - 1))
            else:
                self._delivered.add(key)
                return DeliveryResult(key, "delivered", attempt)

        raise AssertionError("unreachable")
