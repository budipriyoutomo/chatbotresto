"""E6-S2/S3 + E4-S1: authenticate, resolve, dedup, and record an inbound WhatsApp message.

The webhook is public, so this is the trust boundary. Order matters:
1. resolve the instance from the payload id and verify its per-instance secret (constant-time);
2. drop non-text events without touching the DB;
3. reject duplicates by ``wa_message_id`` (idempotency);
4. find-or-create the conversation and record the inbound message.

``tenant_id``/``outlet_id`` come from the resolved instance — never from the payload — so a
forged body cannot write into another tenant.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from uuid import UUID, uuid4

from app.application.ports.clock import Clock
from app.application.ports.metrics import MESSAGE_RECEIVED, MetricsSink, NullMetricsSink
from app.application.ports.repositories import (
    ConversationRepository,
    MessageRepository,
    WhatsappInstanceRepository,
)
from app.application.ports.whatsapp import WebhookThrottle
from app.domain.entities.conversation import Conversation
from app.domain.entities.message import Message
from app.domain.errors import DomainValidationError, WebhookInvalidSecret
from app.domain.services.language_detection import DEFAULT_LANGUAGE, detect_language
from app.domain.value_objects.message_direction import MessageDirection
from app.domain.value_objects.phone_number import normalize_phone_number

logger = logging.getLogger(__name__)

_NO_METRICS = NullMetricsSink()  # module-level so it is not rebuilt per call (ruff B008)


@dataclass(frozen=True)
class InboundMessageEvent:
    """A WUZAPI webhook event, normalised from the raw payload (07 §7 — shape still assumed)."""

    instance_id: str
    message_id: str | None
    from_number: str
    sender_name: str | None
    message_type: str
    text: str | None

    def is_text_message(self) -> bool:
        return self.message_type == "text" and bool(self.message_id) and self.text is not None


class WebhookOutcome(Enum):
    ACCEPTED = auto()  # a new inbound message was recorded
    DUPLICATE = auto()  # wa_message_id already seen — ignore, but answer 200
    IGNORED = auto()  # non-text event, or a sender number we cannot make sense of
    RATE_LIMITED = auto()  # this instance is over its webhook cap — drop, but answer 200


@dataclass(frozen=True)
class ReplyContext:
    """Everything the async reply pipeline needs, captured before the request session closes.

    Carries the instance credentials in memory (never persisted here) so the background task can
    send without re-reading the encrypted token.
    """

    tenant_id: UUID
    outlet_id: UUID
    conversation_id: UUID
    # Row id of the message being answered — excluded from the history window (E5-S2).
    inbound_message_id: UUID
    wuzapi_instance_id: str
    wuzapi_token: str
    customer_phone: str
    inbound_text: str
    # ISO-639-1 hint for the reply and for the fallback message (E5-S3, 08 §2).
    detected_language: str = DEFAULT_LANGUAGE
    # When the inbound message was recorded — the start of the end-to-end latency the reply
    # pipeline reports (E7-S1, 03 §9). Optional so older call sites stay valid.
    received_at: datetime | None = None


@dataclass(frozen=True)
class HandleResult:
    outcome: WebhookOutcome
    conversation_id: UUID | None = None
    message_id: UUID | None = None
    reply: ReplyContext | None = None


class HandleIncomingMessage:
    def __init__(
        self,
        instances: WhatsappInstanceRepository,
        conversations: ConversationRepository,
        messages: MessageRepository,
        clock: Clock,
        *,
        webhook_throttle: WebhookThrottle | None = None,
        metrics: MetricsSink = _NO_METRICS,
    ) -> None:
        self._instances = instances
        self._conversations = conversations
        self._messages = messages
        self._clock = clock
        self._webhook_throttle = webhook_throttle
        self._metrics = metrics

    async def execute(self, event: InboundMessageEvent, provided_secret: str) -> HandleResult:
        instance = await self._instances.get_by_wuzapi_instance_id(event.instance_id)
        # Unknown instance and wrong secret are indistinguishable to the caller (no id probing).
        if instance is None or not secrets.compare_digest(provided_secret, instance.webhook_secret):
            raise WebhookInvalidSecret("invalid webhook secret")

        # After the secret, never before: throttling on an unverified id would let forged
        # payloads starve a real outlet's budget (07 §8).
        if self._webhook_throttle is not None and not self._webhook_throttle.allow(
            event.instance_id
        ):
            logger.warning(
                "webhook flood on instance %s (tenant %s, outlet %s); event dropped",
                event.instance_id,
                instance.tenant_id,
                instance.outlet_id,
            )
            return HandleResult(WebhookOutcome.RATE_LIMITED)

        if not event.is_text_message():
            return HandleResult(WebhookOutcome.IGNORED)
        message_id = event.message_id
        if message_id is None:  # pragma: no cover - guaranteed by is_text_message()
            return HandleResult(WebhookOutcome.IGNORED)

        if await self._messages.exists_by_wa_message_id(message_id):
            return HandleResult(WebhookOutcome.DUPLICATE)

        try:
            customer_phone = normalize_phone_number(event.from_number)
        except DomainValidationError:
            # A sender number we cannot parse: log upstream and drop, never crash the pipeline.
            return HandleResult(WebhookOutcome.IGNORED)

        now = self._clock.now()
        # Detected here, on the inbound path, so the thread carries the latest language even
        # for messages whose reply never happens (throttled, AI down) — 08 §2 reads it back.
        language = detect_language(event.text or "")
        conversation = await self._conversations.get_by_outlet_and_phone(
            instance.tenant_id, instance.outlet_id, customer_phone
        )
        if conversation is None:
            conversation = await self._conversations.add(
                Conversation(
                    id=uuid4(),
                    tenant_id=instance.tenant_id,
                    outlet_id=instance.outlet_id,
                    customer_phone=customer_phone,
                    customer_name=event.sender_name,
                    detected_language=language,
                    last_message_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            conversation.touch(now, event.sender_name)
            conversation.detected_language = language
            await self._conversations.update(instance.tenant_id, conversation)

        message = await self._messages.add(
            Message(
                id=uuid4(),
                conversation_id=conversation.id,
                tenant_id=instance.tenant_id,
                direction=MessageDirection.INBOUND,
                content=event.text or "",
                message_type=event.message_type,
                wa_message_id=message_id,
                created_at=now,
            )
        )
        reply = ReplyContext(
            tenant_id=instance.tenant_id,
            outlet_id=instance.outlet_id,
            conversation_id=conversation.id,
            inbound_message_id=message.id,
            wuzapi_instance_id=instance.wuzapi_instance_id,
            wuzapi_token=instance.wuzapi_token,
            customer_phone=customer_phone,
            inbound_text=event.text or "",
            detected_language=language,
            received_at=now,
        )
        self._metrics.increment(
            MESSAGE_RECEIVED,
            tenant_id=str(instance.tenant_id),
            outlet_id=str(instance.outlet_id),
        )
        return HandleResult(WebhookOutcome.ACCEPTED, conversation.id, message.id, reply)
