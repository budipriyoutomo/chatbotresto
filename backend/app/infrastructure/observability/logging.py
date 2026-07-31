"""E7-S1: structured JSON logging with pipeline context (03 §9).

A message travels through the webhook, the context builder, the model call, and the send — four
places that each log. Without ``tenant_id``/``outlet_id`` on every line, tracing one outlet's
traffic in an aggregator means guessing. So the context is set once, at the entry point of the
pipeline, and rides along on every record emitted underneath it via ``contextvars`` — which
survive ``await`` and stay per-task, unlike a module global shared by concurrent requests.

What must never enter a log line: the customer's message text, tokens, or secrets
(AGENTS §7 #6). The context here carries identifiers only, by construction.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

# Only the fields we deliberately attach; a wider dict would invite message text to creep in.
CONTEXT_FIELDS = ("tenant_id", "outlet_id", "conversation_id", "request_id")

# Default None rather than {}: a mutable default on a ContextVar is shared across every context
# that never sets it, which is exactly the cross-request bleed this module exists to avoid.
_context: ContextVar[dict[str, str] | None] = ContextVar("log_context", default=None)

# Everything LogRecord defines itself — anything outside this set was attached by us.
_RESERVED = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {
    "message",
    "asctime",
    "taskName",
}


@contextmanager
def log_context(**fields: str | None) -> Iterator[None]:
    """Attach identifiers to every log record emitted inside the block.

    ``None`` values are dropped rather than logged as null: an outlet that could not be
    resolved is better represented by an absent field than by noise in every line.
    """
    values = {k: str(v) for k, v in fields.items() if v is not None and k in CONTEXT_FIELDS}
    token: Token[dict[str, str] | None] = _context.set({**(_context.get() or {}), **values})
    try:
        yield
    finally:
        # Reset by token, not by clearing: a nested block must restore its parent's values.
        _context.reset(token)


class LogContextFilter(logging.Filter):
    """Copies the current context onto each record so any formatter can render it."""

    def filter(self, record: logging.LogRecord) -> bool:
        for key, value in (_context.get() or {}).items():
            setattr(record, key, value)
        return True


class JsonLogFormatter(logging.Formatter):
    """One event per line, so a log shipper never has to reassemble a multi-line record."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        extras = {
            k: v for k, v in record.__dict__.items() if k not in _RESERVED and not k.startswith("_")
        }
        payload.update(extras)
        # ensure_ascii keeps non-latin outlet names readable in the shipper rather than escaped.
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO", *, json_output: bool = True) -> None:
    """Install the JSON formatter and the context filter on the root handler.

    Called once at startup. Plain text stays available for local development, where a human
    reads the terminal directly and JSON only gets in the way.
    """
    handler = logging.StreamHandler()
    handler.addFilter(LogContextFilter())
    handler.setFormatter(
        JsonLogFormatter()
        if json_output
        else logging.Formatter("%(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
