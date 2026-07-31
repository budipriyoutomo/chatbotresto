"""E6-S4/S6 + E4-S3: reply send — retry/backoff, outbound record + AI metadata, per-customer cap.

Composition is stubbed here on purpose: this module owns delivery, not generation (the AI
pipeline itself is covered by tests/unit/application/test_generate_reply.py).
"""

import uuid
from datetime import UTC, datetime, timedelta

from app.application.ports.metrics import (
    REPLY_LATENCY_MS,
    WHATSAPP_SEND_FAILURE,
    WHATSAPP_SEND_SUCCESS,
)
from app.application.use_cases.messaging.generate_reply import ComposedReply
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.application.use_cases.messaging.send_reply import SendWhatsappReply
from app.domain.value_objects.message_direction import MessageDirection
from tests.fakes import (
    FakeClock,
    FakeMessageRepository,
    FakeMetricsSink,
    FakeReplyThrottle,
    FakeWhatsappGateway,
)

TENANT = uuid.uuid4()
CONVERSATION = uuid.uuid4()
REPLY_TEXT = "Kami buka 09.00-22.00 setiap hari."


class StubComposer:
    def __init__(self, reply: ComposedReply | None = None) -> None:
        self.reply = reply or ComposedReply(REPLY_TEXT, "fake/model-1", 42)
        self.calls: list[ReplyContext] = []

    async def compose(self, ctx: ReplyContext) -> ComposedReply:
        self.calls.append(ctx)
        return self.reply


NOW = datetime(2026, 7, 22, 9, 0, tzinfo=UTC)


def ctx(
    text: str = "Halo, jam buka sampai jam berapa?", *, received_at: datetime | None = None
) -> ReplyContext:
    return ReplyContext(
        tenant_id=TENANT,
        outlet_id=uuid.uuid4(),
        conversation_id=CONVERSATION,
        inbound_message_id=uuid.uuid4(),
        wuzapi_instance_id="wz-17",
        wuzapi_token="tok-17",  # noqa: S106 - fixture value, not a credential
        customer_phone="6281234567890",
        inbound_text=text,
        received_at=received_at,
    )


def make(
    gateway: FakeWhatsappGateway,
    messages: FakeMessageRepository,
    throttle: FakeReplyThrottle,
    sleeps: list[float] | None = None,
    composer: StubComposer | None = None,
    metrics: FakeMetricsSink | None = None,
) -> SendWhatsappReply:
    async def record_sleep(seconds: float) -> None:
        if sleeps is not None:
            sleeps.append(seconds)

    return SendWhatsappReply(
        gateway,
        messages,
        throttle,
        FakeClock(NOW),
        composer or StubComposer(),
        sleep=record_sleep,
        metrics=metrics or FakeMetricsSink(),
    )


class TestDeliveryMetrics:
    """E7-S1 / 03 §9: keberhasilan kirim WUZAPI dan latensi end-to-end terukur."""

    async def test_a_successful_send_is_counted(self) -> None:
        metrics = FakeMetricsSink()

        await make(
            FakeWhatsappGateway(), FakeMessageRepository(), FakeReplyThrottle(), metrics=metrics
        ).execute(ctx())

        assert metrics.names() == [WHATSAPP_SEND_SUCCESS]

    async def test_a_final_send_failure_is_counted_once_not_per_attempt(self) -> None:
        metrics = FakeMetricsSink()
        gateway = FakeWhatsappGateway(fail=True)

        await make(
            gateway, FakeMessageRepository(), FakeReplyThrottle(), [], metrics=metrics
        ).execute(ctx())

        assert metrics.names() == [WHATSAPP_SEND_FAILURE]

    async def test_end_to_end_latency_is_measured_from_when_the_message_arrived(self) -> None:
        metrics = FakeMetricsSink()
        received = NOW - timedelta(milliseconds=1500)

        await make(
            FakeWhatsappGateway(), FakeMessageRepository(), FakeReplyThrottle(), metrics=metrics
        ).execute(ctx(received_at=received))

        name, value, tags = metrics.measurements[0]
        assert name == REPLY_LATENCY_MS
        assert value == 1500
        assert tags["tenant_id"] == str(TENANT)

    async def test_without_an_arrival_time_no_latency_is_invented(self) -> None:
        metrics = FakeMetricsSink()

        await make(
            FakeWhatsappGateway(), FakeMessageRepository(), FakeReplyThrottle(), metrics=metrics
        ).execute(ctx())

        assert metrics.measurements == []

    async def test_a_throttled_reply_reports_neither_success_nor_latency(self) -> None:
        metrics = FakeMetricsSink()

        await make(
            FakeWhatsappGateway(),
            FakeMessageRepository(),
            FakeReplyThrottle(allow=False),
            metrics=metrics,
        ).execute(ctx(received_at=NOW))

        assert metrics.counters == []
        assert metrics.measurements == []


class TestSend:
    async def test_sends_the_composed_text_and_records_outbound(self) -> None:
        gateway = FakeWhatsappGateway()
        messages = FakeMessageRepository()
        composer = StubComposer()

        await make(gateway, messages, FakeReplyThrottle(), composer=composer).execute(ctx())

        assert gateway.sent == [{"instance_id": "wz-17", "to": "6281234567890", "text": REPLY_TEXT}]
        assert [c.conversation_id for c in composer.calls] == [CONVERSATION]
        assert len(messages.messages) == 1
        out = messages.messages[0]
        assert out.direction is MessageDirection.OUTBOUND
        assert out.tenant_id == TENANT
        assert out.conversation_id == CONVERSATION
        assert out.content == REPLY_TEXT
        assert out.wa_message_id == "out-1"

    async def test_generation_metadata_is_persisted_on_the_outbound_row(self) -> None:
        """E4-S3: which model answered, and how long it took."""
        messages = FakeMessageRepository()

        await make(FakeWhatsappGateway(), messages, FakeReplyThrottle()).execute(ctx())

        assert messages.messages[0].ai_model == "fake/model-1"
        assert messages.messages[0].ai_latency_ms == 42

    async def test_fallback_reply_is_recorded_without_generation_metadata(self) -> None:
        """A fallback is identifiable afterwards precisely by the missing model/latency."""
        messages = FakeMessageRepository()
        composer = StubComposer(ComposedReply("Maaf, sistem sedang bermasalah."))

        await make(FakeWhatsappGateway(), messages, FakeReplyThrottle(), composer=composer).execute(
            ctx()
        )

        out = messages.messages[0]
        assert out.content == "Maaf, sistem sedang bermasalah."
        assert out.ai_model is None
        assert out.ai_latency_ms is None


class TestRetry:
    async def test_retries_with_exponential_backoff_then_succeeds(self) -> None:
        gateway = FakeWhatsappGateway(fail_send_times=2)
        messages = FakeMessageRepository()
        sleeps: list[float] = []

        await make(gateway, messages, FakeReplyThrottle(), sleeps).execute(ctx())

        assert len(gateway.sent) == 1  # third attempt got through
        assert sleeps == [0.5, 1.0]  # base_delay * 2**attempt
        assert messages.messages[0].wa_message_id == "out-3"

    async def test_final_failure_is_still_recorded_without_a_provider_id(self) -> None:
        """AGENTS §5: a final send failure is recorded, never dropped silently."""
        gateway = FakeWhatsappGateway(fail_send_times=99)
        messages = FakeMessageRepository()
        sleeps: list[float] = []

        await make(gateway, messages, FakeReplyThrottle(), sleeps).execute(ctx())

        assert gateway.sent == []
        assert len(sleeps) == 2  # max_retries=2 → 3 attempts, 2 waits
        assert len(messages.messages) == 1
        assert messages.messages[0].wa_message_id is None
        assert messages.messages[0].direction is MessageDirection.OUTBOUND


class TestThrottle:
    async def test_throttled_customer_gets_no_reply_and_no_outbound_row(self) -> None:
        gateway = FakeWhatsappGateway()
        messages = FakeMessageRepository()
        throttle = FakeReplyThrottle(allow=False)

        await make(gateway, messages, throttle).execute(ctx())

        assert gateway.sent == []
        assert messages.messages == []
        assert throttle.calls == ["6281234567890"]
