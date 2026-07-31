"""E7-S1: the periodic trigger E6-S5 was waiting for (09 §6).

E6-S5 built the detection (``use_cases/whatsapp/monitoring.py``) but nothing ever called it, so
a disconnected outlet number could sit unnoticed. This runs it on a loop as a background task
for the life of the process and turns each finding into the ``whatsapp_instance_stale`` counter,
which 09 §6 alerts on.

Two properties matter more than the schedule itself:

* **it must not die.** A transient DB error inside one round would otherwise end monitoring
  silently for the rest of the process — the worst possible failure for a watchdog.
* **it must stop on shutdown.** Cancellation propagates, so lifespan can await it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence

from app.application.ports.metrics import WHATSAPP_INSTANCE_STALE, MetricsSink
from app.domain.entities.whatsapp_instance import WhatsappInstance

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL_SECONDS = 60

# Returns the instances currently considered stale. A callable rather than the use case itself:
# each round needs its own DB session, and owning that is the composition root's job.
StaleDetector = Callable[[], Awaitable[Sequence[WhatsappInstance]]]


class StaleInstanceMonitor:
    def __init__(
        self,
        detect: StaleDetector,
        metrics: MetricsSink,
        *,
        interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    ) -> None:
        self._detect = detect
        self._metrics = metrics
        self._interval = interval_seconds
        self._tick = asyncio.Event()
        self._ticks = 0

    async def run_forever(self) -> None:
        while True:
            await self._run_once()
            self._ticks += 1
            self._tick.set()
            self._tick.clear()
            await asyncio.sleep(self._interval)

    async def _run_once(self) -> None:
        try:
            stale = await self._detect()
        except Exception:
            # Never re-raise: one bad round must not end the watchdog (see module docstring).
            logger.exception("stale whatsapp instance check failed; will retry next interval")
            return
        for instance in stale:
            self._metrics.increment(
                WHATSAPP_INSTANCE_STALE,
                tenant_id=str(instance.tenant_id),
                outlet_id=str(instance.outlet_id),
                instance_id=str(instance.id),
            )

    async def ticked(self, rounds: int) -> None:
        """Wait until at least ``rounds`` checks have completed — a seam for tests, so they can
        assert on real loop behaviour instead of on a single hand-called round."""
        while self._ticks < rounds:
            await self._tick.wait()
