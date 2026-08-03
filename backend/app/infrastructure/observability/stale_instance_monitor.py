"""E7-S1: the periodic trigger E6-S5 was waiting for (09 §6).

E6-S5 built the detection (``use_cases/whatsapp/monitoring.py``) but nothing ever called it, so
a disconnected outlet number could sit unnoticed. This runs it on a loop as a background task
for the life of the process and turns each finding into the ``whatsapp_instance_stale`` counter,
which 09 §6 alerts on.

The loop itself lives in ``infrastructure/scheduling/periodic.py`` — shared with the retention
job, so "a bad round must not kill the watchdog" is guaranteed in one place rather than two.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence

from app.application.ports.metrics import WHATSAPP_INSTANCE_STALE, MetricsSink
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.infrastructure.scheduling.periodic import PeriodicTask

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
        self._task = PeriodicTask(
            "stale whatsapp instance check", self._check, interval_seconds=interval_seconds
        )

    async def run_forever(self) -> None:
        await self._task.run_forever()

    async def ticked(self, rounds: int) -> None:
        await self._task.ticked(rounds)

    async def _check(self) -> None:
        for instance in await self._detect():
            self._metrics.increment(
                WHATSAPP_INSTANCE_STALE,
                tenant_id=str(instance.tenant_id),
                outlet_id=str(instance.outlet_id),
                instance_id=str(instance.id),
            )
