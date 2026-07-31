"""Public WUZAPI webhook (07 §7). No JWT — authenticated by the per-instance secret.

The inbound message is recorded synchronously so idempotency holds across a process restart or
a WUZAPI retry; only then do we answer 200. Any reply generation (AI, Sprint 3 / E6-S4) is
handed to a background task so the webhook itself always returns fast.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request

from app.api.deps import (
    get_clock,
    get_conversation_repo,
    get_message_repo,
    get_metrics,
    get_reply_dispatcher,
    get_wa_instance_repo,
    get_webhook_throttle,
)
from app.api.schemas.common import ok
from app.api.schemas.webhook import WuzapiWebhookPayload
from app.application.ports.clock import Clock
from app.application.ports.metrics import MetricsSink
from app.application.ports.repositories import (
    ConversationRepository,
    MessageRepository,
    WhatsappInstanceRepository,
)
from app.application.ports.whatsapp import ReplyDispatcher, WebhookThrottle
from app.application.use_cases.messaging.handle_incoming_message import (
    HandleIncomingMessage,
    InboundMessageEvent,
    WebhookOutcome,
)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

WEBHOOK_SECRET_HEADER = "X-Webhook-Secret"  # noqa: S105 - header name, not a secret value

_STATUS_TEXT = {
    WebhookOutcome.ACCEPTED: "accepted",
    WebhookOutcome.DUPLICATE: "duplicate_ignored",
    WebhookOutcome.IGNORED: "ignored",
    # Deliberately 200, not 429: a 4xx would make WUZAPI retry the very events we are shedding.
    WebhookOutcome.RATE_LIMITED: "rate_limited",
}


@router.post("/wuzapi")
async def wuzapi_webhook(
    payload: WuzapiWebhookPayload,
    request: Request,
    background: BackgroundTasks,
    instances: WhatsappInstanceRepository = Depends(get_wa_instance_repo),
    conversations: ConversationRepository = Depends(get_conversation_repo),
    messages: MessageRepository = Depends(get_message_repo),
    dispatcher: ReplyDispatcher = Depends(get_reply_dispatcher),
    clock: Clock = Depends(get_clock),
    webhook_throttle: WebhookThrottle = Depends(get_webhook_throttle),
    metrics: MetricsSink = Depends(get_metrics),
) -> dict[str, Any]:
    provided_secret = request.headers.get(WEBHOOK_SECRET_HEADER, "")
    result = await HandleIncomingMessage(
        instances,
        conversations,
        messages,
        clock,
        webhook_throttle=webhook_throttle,
        metrics=metrics,
    ).execute(
        InboundMessageEvent(
            instance_id=payload.instance_id,
            message_id=payload.message_id,
            from_number=payload.from_number,
            sender_name=payload.sender_name,
            message_type=payload.message_type,
            text=payload.text,
        ),
        provided_secret,
    )
    # Record-then-200-then-reply: the reply pipeline runs after the response so WUZAPI never waits.
    if result.outcome is WebhookOutcome.ACCEPTED and result.reply is not None:
        background.add_task(dispatcher.dispatch, result.reply)
    return ok({"status": _STATUS_TEXT[result.outcome]})
