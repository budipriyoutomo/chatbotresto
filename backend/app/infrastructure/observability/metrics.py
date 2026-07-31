"""Interim ``MetricsSink`` implementation (E5-S5, extended E7-S1) — metrics as log lines.

MVP has no metrics backend yet. Writing a parseable line keeps the numbers observable today
(log-based alerting, 09 §6) and makes the swap to a real transport a one-line change in the
container, with no use case touched.

Failures are WARNING so they can drive an alert; measurements are INFO because a latency
reading is routine and should never page anyone on its own.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("app.metrics")

# Which counters mean "something went wrong". Everything else is routine bookkeeping.
_FAILURE_METRICS = frozenset({"ai_failure", "whatsapp_send_failure", "whatsapp_instance_stale"})


def _render_tags(tags: dict[str, str]) -> str:
    # Sorted so the same event always renders identically — greppable, and diffable in tests.
    return " ".join(f"{key}={value}" for key, value in sorted(tags.items()))


class LoggingMetricsSink:
    def increment(self, metric: str, **tags: str) -> None:
        # Tag values are ids by contract (see ports/metrics.py), so this line is safe to ship
        # to any log sink.
        level = logging.WARNING if metric in _FAILURE_METRICS else logging.INFO
        logger.log(level, "metric=%s value=1 %s", metric, _render_tags(tags))

    def observe(self, metric: str, value: float, **tags: str) -> None:
        logger.info("metric=%s value=%g %s", metric, value, _render_tags(tags))
