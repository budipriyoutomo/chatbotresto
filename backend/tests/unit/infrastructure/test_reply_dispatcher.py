"""E6-S4 (+E5-S5): dispatcher failure paths — a broken background reply must never escape.

The happy path needs a real session and is covered by tests/integration/test_reply_dispatcher.py.
"""

import dataclasses
import logging
import uuid
from typing import Any

import pytest

from app.application.ports.metrics import AI_FAILURE
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.domain.services.fallback_message import fallback_text
from app.infrastructure.messaging.reply_dispatcher import FallbackComposer, WhatsappReplyDispatcher
from app.infrastructure.observability.logging import LogContextFilter
from tests.fakes import FakeClock, FakeMetricsSink, FakeReplyThrottle, FakeWhatsappGateway

CTX = ReplyContext(
    tenant_id=uuid.uuid4(),
    outlet_id=uuid.uuid4(),
    conversation_id=uuid.uuid4(),
    inbound_message_id=uuid.uuid4(),
    wuzapi_instance_id="wz-17",
    wuzapi_token="tok-17",  # noqa: S106 - fixture value, not a credential
    customer_phone="6281234567890",
    inbound_text="halo",
)


def exploding_factory() -> Any:
    raise AssertionError("session factory must not be used")


async def test_unconfigured_gateway_drops_the_reply_without_touching_the_db() -> None:
    dispatcher = WhatsappReplyDispatcher(
        exploding_factory,  # type: ignore[arg-type]
        None,
        FakeReplyThrottle(),
        FakeClock(),
    )
    await dispatcher.dispatch(CTX)  # must not raise


async def test_session_failure_is_swallowed_so_wuzapi_never_sees_it() -> None:
    def broken_factory() -> Any:
        raise RuntimeError("database is down")

    dispatcher = WhatsappReplyDispatcher(
        broken_factory,  # type: ignore[arg-type]
        FakeWhatsappGateway(),
        FakeReplyThrottle(),
        FakeClock(),
    )
    await dispatcher.dispatch(CTX)  # must not raise — WUZAPI already got its 200


def _unconfigured_dispatcher() -> WhatsappReplyDispatcher:
    """Gateway is None, so dispatch logs a warning and returns — enough to observe the context."""
    return WhatsappReplyDispatcher(
        exploding_factory,  # type: ignore[arg-type]
        None,
        FakeReplyThrottle(),
        FakeClock(),
    )


async def test_every_line_the_pipeline_logs_is_attributable_to_one_outlet(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """E7-S1 / 03 §9: tracing one outlet's traffic must not mean guessing which line is whose.

    The filter is attached to the handler, as ``configure_logging`` does in production: the
    context has to be read when the record is emitted, not afterwards.
    """
    caplog.handler.addFilter(LogContextFilter())

    with caplog.at_level(logging.WARNING):
        await _unconfigured_dispatcher().dispatch(CTX)

    record = caplog.records[0]
    assert record.tenant_id == str(CTX.tenant_id)  # type: ignore[attr-defined]
    assert record.outlet_id == str(CTX.outlet_id)  # type: ignore[attr-defined]
    assert record.conversation_id == str(CTX.conversation_id)  # type: ignore[attr-defined]


async def test_the_log_context_does_not_leak_past_the_dispatch(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.handler.addFilter(LogContextFilter())

    with caplog.at_level(logging.WARNING):
        await _unconfigured_dispatcher().dispatch(CTX)
        logging.getLogger("app.unrelated").warning("something else entirely")

    assert not hasattr(caplog.records[-1], "tenant_id")


class TestFallbackComposer:
    """E5-S5: a deployment without OpenRouter answers in the customer's language, and counts."""

    async def test_uses_the_conversation_language(self) -> None:
        reply = await FallbackComposer().compose(dataclasses.replace(CTX, detected_language="en"))

        assert reply.text == fallback_text("en")
        assert reply.ai_model is None
        assert reply.ai_latency_ms is None

    async def test_counts_as_an_ai_failure_with_its_own_reason(self) -> None:
        metrics = FakeMetricsSink()

        await FallbackComposer(metrics).compose(CTX)

        assert metrics.counters == [
            (
                AI_FAILURE,
                {
                    "tenant_id": str(CTX.tenant_id),
                    "outlet_id": str(CTX.outlet_id),
                    "reason": "AiGatewayNotConfigured",
                },
            )
        ]
