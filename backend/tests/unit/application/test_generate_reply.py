"""E5-S2 + E4-S3 + E5-S5: AI reply generation — konteks, histori, metadata, retry & fallback."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from app.application.ports.metrics import AI_FAILURE, AI_LATENCY_MS, AI_SUCCESS
from app.application.use_cases.messaging.build_outlet_context import BuildOutletContext
from app.application.use_cases.messaging.generate_reply import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_RETRY_BASE_DELAY,
    DEFAULT_TEMPERATURE,
    GenerateAiReply,
)
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.domain.entities.brand import Brand
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.message import Message
from app.domain.entities.outlet import Outlet
from app.domain.services.fallback_message import fallback_text
from app.domain.value_objects.message_direction import MessageDirection
from app.domain.value_objects.money import Money
from tests.fakes import (
    FakeAiGateway,
    FakeBrandRepository,
    FakeClock,
    FakeFaqRepository,
    FakeMenuRepository,
    FakeMessageRepository,
    FakeMetricsSink,
    FakeOutletRepository,
    FakePromotionRepository,
)

FALLBACK_TEXT = fallback_text("id")

TENANT = uuid.uuid4()
CONVERSATION = uuid.uuid4()
INBOUND_ID = uuid.uuid4()
NOW = datetime(2026, 7, 22, 9, 0, tzinfo=UTC)

BRAND = Brand(id=uuid.uuid4(), tenant_id=TENANT, name="Kopi Kita", slug="kopi-kita")
OUTLET = Outlet(
    id=uuid.uuid4(),
    tenant_id=TENANT,
    brand_id=BRAND.id,
    name="Sudirman",
    slug="sudirman",
    phone="6281100000001",
)


def ctx(text: str = "Ada promo apa?", *, language: str = "id") -> ReplyContext:
    return ReplyContext(
        tenant_id=TENANT,
        outlet_id=OUTLET.id,
        conversation_id=CONVERSATION,
        inbound_message_id=INBOUND_ID,
        wuzapi_instance_id="wz-17",
        wuzapi_token="tok-17",  # noqa: S106 - fixture value, not a credential
        customer_phone="6281234567890",
        inbound_text=text,
        detected_language=language,
    )


def message(content: str, direction: MessageDirection, *, id: uuid.UUID | None = None) -> Message:
    return Message(
        id=id or uuid.uuid4(),
        conversation_id=CONVERSATION,
        tenant_id=TENANT,
        direction=direction,
        content=content,
        created_at=NOW,
    )


def make(
    ai: FakeAiGateway,
    messages: FakeMessageRepository | None = None,
    *,
    menus: list[MenuItem] | None = None,
    metrics: FakeMetricsSink | None = None,
    sleeps: list[float] | None = None,
) -> GenerateAiReply:
    builder = BuildOutletContext(
        FakeOutletRepository([OUTLET]),
        FakeBrandRepository([BRAND]),
        FakeMenuRepository(menus or []),
        FakeFaqRepository(),
        FakePromotionRepository(),
        FakeClock(NOW),
    )
    recorded = sleeps if sleeps is not None else []

    async def sleep(seconds: float) -> None:
        recorded.append(seconds)

    return GenerateAiReply(
        builder,
        messages or FakeMessageRepository(),
        ai,
        metrics=metrics or FakeMetricsSink(),
        sleep=sleep,
    )


class TestGenerateAiReply:
    async def test_returns_model_answer_with_generation_metadata(self) -> None:
        ai = FakeAiGateway(text="  Kami buka 09.00-22.00.  ", model="anthropic/x", latency_ms=123)

        reply = await make(ai).compose(ctx())

        assert reply.text == "Kami buka 09.00-22.00."  # trimmed
        assert reply.ai_model == "anthropic/x"
        assert reply.ai_latency_ms == 123

    async def test_prompt_carries_the_outlet_context_and_the_customer_message(self) -> None:
        ai = FakeAiGateway()
        menu = MenuItem(
            id=uuid.uuid4(),
            tenant_id=TENANT,
            brand_id=BRAND.id,
            outlet_id=None,
            name="Es Kopi Susu",
            price=Money(Decimal("24000.00")),
        )

        await make(ai, menus=[menu]).compose(ctx("Ada Es Kopi Susu?"))

        prompt = ai.calls[0]
        assert prompt[0].role == "system"
        assert "Es Kopi Susu | IDR 24000.00 | tersedia" in prompt[0].content
        assert prompt[-1].role == "user"
        assert "Ada Es Kopi Susu?" in prompt[-1].content

    async def test_model_parameters_follow_the_documented_defaults(self) -> None:
        ai = FakeAiGateway()

        await make(ai).compose(ctx())

        assert ai.params == [(DEFAULT_TEMPERATURE, DEFAULT_MAX_TOKENS)]

    async def test_history_is_included_without_the_message_being_answered(self) -> None:
        ai = FakeAiGateway()
        messages = FakeMessageRepository(
            [
                message("Halo", MessageDirection.INBOUND),
                message("Halo juga!", MessageDirection.OUTBOUND),
                message("Ada promo apa?", MessageDirection.INBOUND, id=INBOUND_ID),
            ]
        )

        await make(ai, messages).compose(ctx("Ada promo apa?"))

        prompt = ai.calls[0]
        # Inbound history is fenced as data since v3 (E5-S6); outbound is our own text.
        assert [m.role for m in prompt[1:-1]] == ["user", "assistant"]
        assert '"""\nHalo\n"""' in prompt[1].content
        assert prompt[2].content == "Halo juga!"

    async def test_history_is_capped_at_ten_turns(self) -> None:
        ai = FakeAiGateway()
        messages = FakeMessageRepository(
            [message(f"pesan {i}", MessageDirection.INBOUND) for i in range(25)]
        )

        await make(ai, messages).compose(ctx())

        history = ai.calls[0][1:-1]
        assert len(history) == 10
        assert '"""\npesan 24\n"""' in history[-1].content

    async def test_gateway_failure_falls_back_instead_of_raising(self) -> None:
        ai = FakeAiGateway(fail=True)

        reply = await make(ai).compose(ctx())

        assert reply.text == FALLBACK_TEXT
        assert reply.ai_model is None
        assert reply.ai_latency_ms is None

    async def test_empty_answer_is_treated_as_a_failure(self) -> None:
        ai = FakeAiGateway(text="   ")

        reply = await make(ai).compose(ctx())

        assert reply.text == FALLBACK_TEXT
        assert reply.ai_model is None

    async def test_missing_outlet_falls_back_rather_than_crashing_the_pipeline(self) -> None:
        ai = FakeAiGateway()
        builder = BuildOutletContext(
            FakeOutletRepository([]),
            FakeBrandRepository([BRAND]),
            FakeMenuRepository(),
            FakeFaqRepository(),
            FakePromotionRepository(),
            FakeClock(NOW),
        )

        reply = await GenerateAiReply(builder, FakeMessageRepository(), ai).compose(ctx())

        assert reply.text == FALLBACK_TEXT
        assert ai.calls == []


class TestAiRetry:
    """E5-S5 / 08 §2: timeout & 5xx dicoba ulang maksimal 2x dengan backoff."""

    async def test_a_transient_failure_is_retried_and_the_answer_still_arrives(self) -> None:
        ai = FakeAiGateway(fail_times=1, text="Buka sampai 22.00.")
        metrics = FakeMetricsSink()

        reply = await make(ai, metrics=metrics).compose(ctx())

        assert reply.text == "Buka sampai 22.00."
        assert reply.ai_model == ai.model
        assert len(ai.calls) == 2
        assert metrics.names() == [AI_SUCCESS]  # a recovered call is not a failure

    async def test_gives_up_after_two_retries_and_backs_off_exponentially(self) -> None:
        ai = FakeAiGateway(fail=True)
        sleeps: list[float] = []

        reply = await make(ai, sleeps=sleeps).compose(ctx())

        assert len(ai.calls) == 3  # 1 attempt + 2 retries
        assert sleeps == [DEFAULT_RETRY_BASE_DELAY, DEFAULT_RETRY_BASE_DELAY * 2]
        assert reply.text == FALLBACK_TEXT

    async def test_context_lookup_failure_is_not_retried(self) -> None:
        # EntityNotFound is deterministic — retrying only delays the fallback.
        ai = FakeAiGateway()
        sleeps: list[float] = []
        builder = BuildOutletContext(
            FakeOutletRepository([]),
            FakeBrandRepository([BRAND]),
            FakeMenuRepository(),
            FakeFaqRepository(),
            FakePromotionRepository(),
            FakeClock(NOW),
        )

        async def sleep(seconds: float) -> None:
            sleeps.append(seconds)

        reply = await GenerateAiReply(builder, FakeMessageRepository(), ai, sleep=sleep).compose(
            ctx()
        )

        assert sleeps == []
        assert reply.text == FALLBACK_TEXT

    async def test_the_prompt_is_rebuilt_identically_on_every_attempt(self) -> None:
        ai = FakeAiGateway(fail_times=2)

        await make(ai).compose(ctx())

        assert len(ai.calls) == 3
        assert ai.calls[0] == ai.calls[1] == ai.calls[2]


class TestFallbackIsLanguageAware:
    """E5-S5 / 08 §2: pesan fallback memakai `conversations.detected_language`."""

    async def test_english_conversation_gets_the_english_fallback(self) -> None:
        ai = FakeAiGateway(fail=True)

        reply = await make(ai).compose(ctx("Are you open?", language="en"))

        assert reply.text == fallback_text("en")
        assert reply.text != FALLBACK_TEXT

    async def test_japanese_conversation_gets_the_japanese_fallback(self) -> None:
        ai = FakeAiGateway(fail=True)

        reply = await make(ai).compose(ctx("営業時間は？", language="ja"))

        assert reply.text == fallback_text("ja")

    async def test_unknown_language_falls_back_to_indonesian(self) -> None:
        ai = FakeAiGateway(fail=True)

        reply = await make(ai).compose(ctx(language="xx"))

        assert reply.text == FALLBACK_TEXT


class TestAiFailureMetric:
    """E5-S5 / 08 §2: kegagalan final menaikkan metrik `ai_failure`."""

    async def test_final_failure_increments_ai_failure_once_with_scope_tags(self) -> None:
        ai = FakeAiGateway(fail=True)
        metrics = FakeMetricsSink()

        await make(ai, metrics=metrics).compose(ctx())

        assert len(metrics.counters) == 1
        name, tags = metrics.counters[0]
        assert name == AI_FAILURE
        assert tags["tenant_id"] == str(TENANT)
        assert tags["outlet_id"] == str(OUTLET.id)
        assert tags["reason"] == "AiGenerationFailed"

    async def test_metric_tags_never_carry_the_customer_message_or_credentials(self) -> None:
        # AGENTS.md §7 #6 — ids only; message text and tokens stay out of telemetry.
        ai = FakeAiGateway(fail=True)
        metrics = FakeMetricsSink()

        await make(ai, metrics=metrics).compose(ctx("nomor kartu saya 4111"))

        _, tags = metrics.counters[0]
        joined = " ".join(tags.values())
        assert "4111" not in joined
        assert "tok-17" not in joined

    async def test_missing_outlet_is_reported_under_its_own_reason(self) -> None:
        ai = FakeAiGateway()
        metrics = FakeMetricsSink()
        builder = BuildOutletContext(
            FakeOutletRepository([]),
            FakeBrandRepository([BRAND]),
            FakeMenuRepository(),
            FakeFaqRepository(),
            FakePromotionRepository(),
            FakeClock(NOW),
        )

        await GenerateAiReply(builder, FakeMessageRepository(), ai, metrics=metrics).compose(ctx())

        assert [name for name, _ in metrics.counters] == [AI_FAILURE]
        assert metrics.counters[0][1]["reason"] == "EntityNotFound"

    async def test_successful_generation_emits_no_failure_metric(self) -> None:
        metrics = FakeMetricsSink()

        await make(FakeAiGateway(), metrics=metrics).compose(ctx())

        assert AI_FAILURE not in metrics.names()

    async def test_a_successful_generation_reports_the_answering_model_and_its_latency(
        self,
    ) -> None:
        """E7-S1 / 03 §9: tingkat keberhasilan AI + latensi panggilan model."""
        metrics = FakeMetricsSink()
        ai = FakeAiGateway(model="anthropic/x", latency_ms=910)

        await make(ai, metrics=metrics).compose(ctx())

        assert metrics.names() == [AI_SUCCESS]
        assert metrics.counters[0][1]["model"] == "anthropic/x"
        name, value, tags = metrics.measurements[0]
        assert (name, value) == (AI_LATENCY_MS, 910.0)
        assert tags["outlet_id"] == str(OUTLET.id)

    async def test_a_failed_generation_reports_no_latency(self) -> None:
        metrics = FakeMetricsSink()

        await make(FakeAiGateway(fail=True), metrics=metrics).compose(ctx())

        assert metrics.measurements == []


class TestDeclinedToAnswerIsRecorded:
    """E7-S6 (keputusan 31 Jul 2026): dinilai sekali saat balasan dibuat, bukan ditebak ulang."""

    async def test_a_refusal_to_invent_is_flagged(self) -> None:
        ai = FakeAiGateway(text="Maaf, saya tidak memiliki informasi itu.")

        reply = await make(ai).compose(ctx())

        assert reply.declined_to_answer is True

    async def test_a_real_answer_is_not_flagged(self) -> None:
        ai = FakeAiGateway(text="Es Kopi Susu IDR 24000.00.")

        reply = await make(ai).compose(ctx())

        assert reply.declined_to_answer is False

    async def test_the_fallback_is_not_a_refusal_to_invent(self) -> None:
        """Fallback berarti model tak pernah menjawab — beda hal, dan sudah dihitung terpisah."""
        reply = await make(FakeAiGateway(fail=True)).compose(ctx())

        assert reply.text == FALLBACK_TEXT
        assert reply.declined_to_answer is False
