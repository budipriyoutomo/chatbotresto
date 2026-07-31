"""Metrics port (04 §3.2). Use cases record events without knowing where the numbers end up.

Two verbs, because 03 §9 asks two kinds of question: *how often* something happened
(``increment``) and *how long* it took (``observe``). The real transport (Prometheus/OTel)
is still ahead; until then the app wires ``infrastructure/observability/metrics.py``, which
writes structured log lines.

Tag values are identifiers only. Never pass message content, phone numbers, tokens, or
anything else that must not appear in telemetry (AGENTS.md §7 #6).
"""

from __future__ import annotations

from typing import Protocol

# Metric names — constants, so a typo cannot silently create a second series.
#
# Counters (03 §9: AI success rate, WUZAPI send success rate, messages per outlet):
AI_FAILURE = "ai_failure"
AI_SUCCESS = "ai_success"
WHATSAPP_SEND_FAILURE = "whatsapp_send_failure"
WHATSAPP_SEND_SUCCESS = "whatsapp_send_success"
MESSAGE_RECEIVED = "message_received"
WHATSAPP_INSTANCE_STALE = "whatsapp_instance_stale"
# Measurements (03 §9: end-to-end latency per message):
AI_LATENCY_MS = "ai_latency_ms"
REPLY_LATENCY_MS = "reply_latency_ms"


class MetricsSink(Protocol):
    def increment(self, metric: str, **tags: str) -> None:
        """Add one to ``metric``, dimensioned by ``tags``."""
        ...

    def observe(self, metric: str, value: float, **tags: str) -> None:
        """Record a measured ``value`` (latency in ms) for ``metric``."""
        ...


class NullMetricsSink:
    """Default sink: records nothing. Keeps metrics optional for callers that do not wire one."""

    def increment(self, metric: str, **tags: str) -> None:
        return None

    def observe(self, metric: str, value: float, **tags: str) -> None:
        return None
