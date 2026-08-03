"""A background loop that refuses to die (E7-S1, reused by retention).

Two unattended jobs now run for the life of the process — the disconnected-instance watchdog
(E6-S5) and conversation anonymisation (PRD §12). Both need the same two properties, and both
would be quietly useless without them:

* **one bad round must not end the loop.** A transient DB error inside a watchdog that then
  stops watching is the worst possible failure: everything looks fine because nothing complains.
* **cancellation must propagate**, so lifespan can await a clean shutdown.

Written once here rather than twice, so a fix to either property applies to both.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)


class PeriodicTask:
    def __init__(
        self, name: str, run: Callable[[], Awaitable[None]], *, interval_seconds: int
    ) -> None:
        self._name = name
        self._run = run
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
            await self._run()
        except asyncio.CancelledError:
            raise
        except Exception:
            # Never re-raise: see the module docstring.
            logger.exception("%s failed; will retry next interval", self._name)

    async def ticked(self, rounds: int) -> None:
        """Wait until at least ``rounds`` runs have completed — a seam for tests, so they can
        assert on real loop behaviour instead of on a single hand-called round."""
        while self._ticks < rounds:
            await self._tick.wait()
