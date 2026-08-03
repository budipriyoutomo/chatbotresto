"""E5-S2 (+E4-S3, E5-S5): turn an inbound message into an AI answer grounded in the outlet context.

Pipeline: build the DATA OUTLET block (E5-S1) → take the last N turns of the conversation →
assemble prompt v1 (12 §2) → one completion through the ``AiGateway`` port.

A failure here never leaves the customer unanswered (AGENTS.md §10 #10). Per 08 §2 the
completion is retried up to ``max_retries`` times with exponential backoff; if it still fails
the customer gets the fallback text in the conversation's detected language, the ``ai_failure``
counter goes up, and the outbound row is still recorded — without ``ai_model``/``ai_latency_ms``,
which is what marks it as un-generated.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from app.application.ports.ai import AiGateway
from app.application.ports.metrics import (
    AI_FAILURE,
    AI_LATENCY_MS,
    AI_SUCCESS,
    MetricsSink,
    NullMetricsSink,
)
from app.application.ports.repositories import MessageRepository
from app.application.use_cases.messaging.build_outlet_context import BuildOutletContext
from app.application.use_cases.messaging.build_prompt import build_prompt
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.domain.entities.message import Message
from app.domain.errors import AiGenerationFailed, EntityNotFound
from app.domain.services.answer_classification import looks_like_dont_know
from app.domain.services.fallback_message import fallback_text

logger = logging.getLogger(__name__)

Sleeper = Callable[[float], Awaitable[None]]

# 12 §4 — consistency over creativity, and a history window small enough to bound both cost
# and the prompt-injection surface.
DEFAULT_TEMPERATURE = 0.3
DEFAULT_MAX_TOKENS = 400
DEFAULT_HISTORY_LIMIT = 10

# 08 §2 — same shape as the WUZAPI send retry (E6-S4): 2 retries, 0.5s then 1s.
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BASE_DELAY = 0.5

_NO_METRICS = NullMetricsSink()  # module-level so it is not rebuilt per call (ruff B008)


@dataclass(frozen=True)
class ComposedReply:
    """The text to send plus the generation metadata recorded on the outbound row (E4-S3).

    ``ai_model`` is None exactly when the text is the fallback, not a generated answer.
    """

    text: str
    ai_model: str | None = None
    ai_latency_ms: int | None = None
    # E7-S6: the model answered but declined to invent (12 §2.1 rule 2). Judged once, here,
    # so analytics counts a recorded fact instead of re-reading the text later.
    declined_to_answer: bool = False


class ReplyComposer(Protocol):
    """What :class:`SendWhatsappReply` needs to know about reply generation."""

    async def compose(self, ctx: ReplyContext) -> ComposedReply: ...


class GenerateAiReply:
    def __init__(
        self,
        context_builder: BuildOutletContext,
        messages: MessageRepository,
        ai: AiGateway,
        *,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_base_delay: float = DEFAULT_RETRY_BASE_DELAY,
        sleep: Sleeper = asyncio.sleep,
        metrics: MetricsSink = _NO_METRICS,
    ) -> None:
        self._context_builder = context_builder
        self._messages = messages
        self._ai = ai
        self._history_limit = history_limit
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._max_retries = max_retries
        self._retry_base_delay = retry_base_delay
        self._sleep = sleep
        self._metrics = metrics

    async def compose(self, ctx: ReplyContext) -> ComposedReply:
        try:
            return await self._generate(ctx)
        except (AiGenerationFailed, EntityNotFound) as exc:
            reason = type(exc).__name__
            logger.warning(
                "ai reply failed for conversation %s (%s); sending fallback",
                ctx.conversation_id,
                reason,
            )
            # Ids only — the customer's message and the instance token stay out of telemetry.
            self._metrics.increment(
                AI_FAILURE,
                tenant_id=str(ctx.tenant_id),
                outlet_id=str(ctx.outlet_id),
                reason=reason,
            )
            return ComposedReply(fallback_text(ctx.detected_language))

    async def _generate(self, ctx: ReplyContext) -> ComposedReply:
        # Outside the retry loop on purpose: a missing outlet (EntityNotFound) is deterministic,
        # so retrying it would only delay the fallback the customer is waiting for.
        context = await self._context_builder.execute(ctx.tenant_id, ctx.outlet_id)
        history = await self._recent_history(ctx)
        prompt = build_prompt(context, history, ctx.inbound_text, ctx.detected_language)

        for attempt in range(self._max_retries + 1):
            try:
                completion = await self._ai.complete(
                    prompt, temperature=self._temperature, max_tokens=self._max_tokens
                )
                text = completion.text.strip()
                if not text:
                    # An empty body is as useless as no answer, and just as often transient.
                    raise AiGenerationFailed("model returned an empty answer")
                # 03 §9: paired with ai_failure, these two give the AI success rate; the model
                # is a tag so a bad route shows up without needing a separate series.
                tags = {"tenant_id": str(ctx.tenant_id), "outlet_id": str(ctx.outlet_id)}
                self._metrics.increment(AI_SUCCESS, model=completion.model, **tags)
                self._metrics.observe(AI_LATENCY_MS, float(completion.latency_ms), **tags)
                return ComposedReply(
                    text,
                    completion.model,
                    completion.latency_ms,
                    declined_to_answer=looks_like_dont_know(text),
                )
            except AiGenerationFailed:
                if attempt == self._max_retries:
                    raise
                await self._sleep(self._retry_base_delay * (2**attempt))
        raise AiGenerationFailed("unreachable")  # pragma: no cover - loop always exits above

    async def _recent_history(self, ctx: ReplyContext) -> list[Message]:
        """Previous turns only — the message being answered is the [PESAN BARU] block, and
        including it twice would let the model treat its own quoted copy as context."""
        rows = await self._messages.list_recent(
            ctx.tenant_id, ctx.conversation_id, limit=self._history_limit + 1
        )
        return [m for m in rows if m.id != ctx.inbound_message_id][-self._history_limit :]
