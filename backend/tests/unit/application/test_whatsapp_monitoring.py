"""E6-S5: detect instances disconnected past the alert threshold (09 §6)."""

import uuid
from datetime import UTC, datetime, timedelta

from app.application.use_cases.whatsapp.monitoring import DetectStaleWhatsappInstances
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.value_objects.whatsapp_status import WhatsappStatus
from tests.fakes import FakeClock, FakeWhatsappInstanceRepository

NOW = datetime(2026, 7, 24, 12, 0, tzinfo=UTC)


def instance(status: WhatsappStatus, last_connected_at: datetime | None) -> WhatsappInstance:
    return WhatsappInstance(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        outlet_id=uuid.uuid4(),
        phone_number=f"628{uuid.uuid4().int % 10**9:09d}",
        wuzapi_instance_id=f"wz-{uuid.uuid4().hex[:6]}",
        wuzapi_token="tok",
        webhook_secret="whsec",
        status=status,
        last_connected_at=last_connected_at,
    )


def detect(instances: FakeWhatsappInstanceRepository) -> DetectStaleWhatsappInstances:
    return DetectStaleWhatsappInstances(instances, FakeClock(NOW), threshold_seconds=300)


class TestDetectStale:
    async def test_flags_instance_disconnected_longer_than_threshold(self) -> None:
        stale = instance(WhatsappStatus.DISCONNECTED, NOW - timedelta(minutes=10))
        found = await detect(FakeWhatsappInstanceRepository([stale])).execute()
        assert [i.id for i in found] == [stale.id]

    async def test_flags_instance_that_never_connected(self) -> None:
        never = instance(WhatsappStatus.DISCONNECTED, None)
        found = await detect(FakeWhatsappInstanceRepository([never])).execute()
        assert [i.id for i in found] == [never.id]

    async def test_ignores_recently_dropped_instance_inside_the_grace_window(self) -> None:
        recent = instance(WhatsappStatus.DISCONNECTED, NOW - timedelta(minutes=2))
        assert await detect(FakeWhatsappInstanceRepository([recent])).execute() == []

    async def test_ignores_connected_instances(self) -> None:
        healthy = instance(WhatsappStatus.CONNECTED, NOW - timedelta(hours=3))
        assert await detect(FakeWhatsappInstanceRepository([healthy])).execute() == []

    async def test_pairing_counts_as_not_connected(self) -> None:
        pairing = instance(WhatsappStatus.PAIRING, NOW - timedelta(minutes=30))
        found = await detect(FakeWhatsappInstanceRepository([pairing])).execute()
        assert [i.id for i in found] == [pairing.id]
