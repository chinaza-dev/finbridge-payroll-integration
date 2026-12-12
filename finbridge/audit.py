"""Structured, append-only audit log for every record the pipeline touches."""
import json
import logging
from datetime import datetime, timezone
from typing import Any

_logger = logging.getLogger("finbridge.audit")


def audit(event: str, **fields: Any) -> dict[str, Any]:
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    _logger.info(json.dumps(entry, default=str, sort_keys=True))
    return entry
