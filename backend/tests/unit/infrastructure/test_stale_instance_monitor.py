"""E7-S1 (menutup E6-S5): pemicu periodik deteksi instance WA terputus (09 §6)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

from app.application.ports.metrics import WHATSAPP_INSTANCE_STALE
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.infrastructure.observability.stale_instance_monitor import StaleInstanceMonitor
from tests.fakes import FakeMetricsSink

TENANT = uuid.uuid4()
OUTLET = uuid.uuid4()


def _instance() -> WhatsappInstance:
    return WhatsappInstance(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        outlet_id=OUTLET,
        phone_number="6280000000000",
        wuzapi_instance_id="wz-17",
        wuzapi_token="tok",  # noqa: S106 - fixture value, not a credential
        webhook_secret="whsec",  # noqa: S106 - fixture value, not a credential
        last_connected_at=datetime(2026, 7, 22, 8, 0, tzinfo=UTC),
    )


class StubDetector:
    """Stands in for DetectStaleWhatsappInstances plus the session it would need."""

    def __init__(self, *rounds: list[WhatsappInstance] | Exception) -> None:
        self._rounds = list(rounds)
        self.runs = 0

    async def __call__(self) -> list[WhatsappInstance]:
        result = self._rounds[min(self.runs, len(self._rounds) - 1)]
        self.runs += 1
        if isinstance(result, Exception):
            raise result
        return result


async def _run_rounds(monitor: StaleInstanceMonitor, rounds: int) -> None:
    """Let the loop run a fixed number of ticks, then stop it."""
    task = asyncio.create_task(monitor.run_forever())
    await monitor.ticked(rounds)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


class TestStaleInstanceMonitor:
    async def test_a_stale_instance_raises_the_alert_metric_with_scope_tags(self) -> None:
        metrics = FakeMetricsSink()
        detector = StubDetector([_instance()])
        monitor = StaleInstanceMonitor(detector, metrics, interval_seconds=0)

        await _run_rounds(monitor, 1)

        assert metrics.names()[0] == WHATSAPP_INSTANCE_STALE
        tags = metrics.counters[0][1]
        assert tags["tenant_id"] == str(TENANT)
        assert tags["outlet_id"] == str(OUTLET)

    async def test_it_keeps_checking_rather_than_running_once(self) -> None:
        detector = StubDetector([])
        monitor = StaleInstanceMonitor(detector, FakeMetricsSink(), interval_seconds=0)

        await _run_rounds(monitor, 3)

        assert detector.runs >= 3

    async def test_a_healthy_fleet_raises_nothing(self) -> None:
        metrics = FakeMetricsSink()
        monitor = StaleInstanceMonitor(StubDetector([]), metrics, interval_seconds=0)

        await _run_rounds(monitor, 2)

        assert metrics.counters == []

    async def test_a_failing_round_does_not_kill_the_loop(self) -> None:
        """A transient DB error must not silently end monitoring for the rest of the process."""
        metrics = FakeMetricsSink()
        detector = StubDetector(RuntimeError("database is down"), [_instance()])
        monitor = StaleInstanceMonitor(detector, metrics, interval_seconds=0)

        await _run_rounds(monitor, 2)

        assert detector.runs >= 2
        assert metrics.names() == [WHATSAPP_INSTANCE_STALE]

    async def test_cancellation_stops_the_loop_cleanly(self) -> None:
        detector = StubDetector([])
        monitor = StaleInstanceMonitor(detector, FakeMetricsSink(), interval_seconds=0)

        task = asyncio.create_task(monitor.run_forever())
        await monitor.ticked(1)
        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass
        assert task.done()
