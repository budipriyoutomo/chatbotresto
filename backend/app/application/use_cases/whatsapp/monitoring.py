"""E6-S5: flag WhatsApp instances that have been disconnected too long (09 §6).

Detection only. The periodic trigger and the real alert transport (structured log sink / ops
channel) land with observability in Sprint 4 (E7-S1); here the "alert" is a warning log and the
returned list, which a scheduler or an ops endpoint can consume.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import timedelta

from app.application.ports.clock import Clock
from app.application.ports.repositories import WhatsappInstanceRepository
from app.domain.entities.whatsapp_instance import WhatsappInstance

logger = logging.getLogger(__name__)

DEFAULT_THRESHOLD_SECONDS = 300  # 5 minutes (09 §6)


class DetectStaleWhatsappInstances:
    def __init__(
        self,
        instances: WhatsappInstanceRepository,
        clock: Clock,
        *,
        threshold_seconds: int = DEFAULT_THRESHOLD_SECONDS,
    ) -> None:
        self._instances = instances
        self._clock = clock
        self._threshold_seconds = threshold_seconds

    async def execute(self) -> Sequence[WhatsappInstance]:
        cutoff = self._clock.now() - timedelta(seconds=self._threshold_seconds)
        stale = await self._instances.list_disconnected_before(cutoff)
        for instance in stale:
            logger.warning(
                "whatsapp instance %s (outlet %s) disconnected since %s",
                instance.id,
                instance.outlet_id,
                instance.last_connected_at,
            )
        return stale
