"""E6-S4 + E6-S6 (+E5-S2, E4-S3): compose, send with retry, and record the outbound row.

Composition is injected (``ReplyComposer``): the AI pipeline in production, anything in tests.
This module owns only the transport concerns — throttle, retry, and persistence — so swapping
how a reply is produced never touches the delivery guarantees.

Failure policy (AGENTS.md §5): retry the send with exponential backoff up to ``max_retries``;
a final failure is still recorded as an outbound message and logged, never lost silently.
The generation metadata from the composer is stored on that row (``ai_model``/``ai_latency_ms``,
E4-S3) and stays empty when the text was a fallback rather than a generated answer.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from uuid import uuid4

from app.application.ports.clock import Clock
from app.application.ports.metrics import (
    REPLY_LATENCY_MS,
    WHATSAPP_SEND_FAILURE,
    WHATSAPP_SEND_SUCCESS,
    MetricsSink,
    NullMetricsSink,
)
from app.application.ports.repositories import MessageRepository
from app.application.ports.whatsapp import ReplyThrottle, WhatsappGateway
from app.application.use_cases.messaging.generate_reply import ReplyComposer
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.domain.entities.message import Message
from app.domain.errors import WhatsappGatewayUnavailable
from app.domain.value_objects.message_direction import MessageDirection

logger = logging.getLogger(__name__)

Sleeper = Callable[[float], Awaitable[None]]

_NO_METRICS = NullMetricsSink()  # module-level so it is not rebuilt per call (ruff B008)


class SendWhatsappReply:
    def __init__(
        self,
        gateway: WhatsappGateway,
        messages: MessageRepository,
        throttle: ReplyThrottle,
        clock: Clock,
        composer: ReplyComposer,
        *,
        max_retries: int = 2,
        base_delay: float = 0.5,
        sleep: Sleeper = asyncio.sleep,
        metrics: MetricsSink = _NO_METRICS,
    ) -> None:
        self._gateway = gateway
        self._messages = messages
        self._throttle = throttle
        self._clock = clock
        self._composer = composer
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._sleep = sleep
        self._metrics = metrics

    async def execute(self, ctx: ReplyContext) -> None:
        if not self._throttle.allow(ctx.customer_phone):
            # Over the per-customer cap: drop the reply (still hold the inbound record).
            # Not counted as a delivery outcome — nothing was attempted.
            logger.warning("reply throttled for customer %s", ctx.customer_phone)
            return

        reply = await self._composer.compose(ctx)
        wa_message_id = await self._send_with_retry(ctx, reply.text)
        now = self._clock.now()
        await self._messages.add(
            Message(
                id=uuid4(),
                conversation_id=ctx.conversation_id,
                tenant_id=ctx.tenant_id,
                direction=MessageDirection.OUTBOUND,
                content=reply.text,
                wa_message_id=wa_message_id,
                ai_model=reply.ai_model,
                ai_latency_ms=reply.ai_latency_ms,
                declined_to_answer=reply.declined_to_answer,
                created_at=now,
            )
        )
        self._report(ctx, delivered=wa_message_id is not None, finished_at=now)

    def _report(self, ctx: ReplyContext, *, delivered: bool, finished_at: datetime) -> None:
        """03 §9: WUZAPI send success rate, and end-to-end latency per message."""
        tags = {"tenant_id": str(ctx.tenant_id), "outlet_id": str(ctx.outlet_id)}
        self._metrics.increment(
            WHATSAPP_SEND_SUCCESS if delivered else WHATSAPP_SEND_FAILURE, **tags
        )
        if ctx.received_at is not None:
            elapsed_ms = (finished_at - ctx.received_at).total_seconds() * 1000
            self._metrics.observe(REPLY_LATENCY_MS, elapsed_ms, **tags)

    async def _send_with_retry(self, ctx: ReplyContext, text: str) -> str | None:
        for attempt in range(self._max_retries + 1):
            try:
                return await self._gateway.send_text(
                    instance_id=ctx.wuzapi_instance_id,
                    token=ctx.wuzapi_token,
                    to=ctx.customer_phone,
                    text=text,
                )
            except WhatsappGatewayUnavailable:
                if attempt == self._max_retries:
                    # Final failure: record the attempt (below) and log; a real delivery-status
                    # column is out of scope for MVP (06 §3.11).
                    logger.warning(
                        "reply send failed after %d attempts for conversation %s",
                        attempt + 1,
                        ctx.conversation_id,
                    )
                    return None
                await self._sleep(self._base_delay * (2**attempt))
        return None  # pragma: no cover - loop always returns
