"""Background reply dispatcher (E6-S4, AI pipeline wired in E5-S2).

Wraps :class:`SendWhatsappReply` with its own DB session because it runs after the HTTP
response, once the request-scoped session is gone. Any error is logged and swallowed — a
failed background reply must never surface to WUZAPI, which has already received its 200.
"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.ports.ai import AiGateway
from app.application.ports.clock import Clock
from app.application.ports.metrics import AI_FAILURE, MetricsSink, NullMetricsSink
from app.application.ports.whatsapp import ReplyThrottle, WhatsappGateway
from app.application.use_cases.messaging.build_outlet_context import BuildOutletContext
from app.application.use_cases.messaging.generate_reply import (
    ComposedReply,
    GenerateAiReply,
    ReplyComposer,
)
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.application.use_cases.messaging.send_reply import SendWhatsappReply
from app.domain.services.fallback_message import fallback_text
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.faq_repository import SqlAlchemyFaqRepository
from app.infrastructure.db.repositories.menu_repository import SqlAlchemyMenuRepository
from app.infrastructure.db.repositories.message_repository import SqlAlchemyMessageRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.promotion_repository import SqlAlchemyPromotionRepository
from app.infrastructure.observability.logging import log_context

logger = logging.getLogger(__name__)


class FallbackComposer:
    """Used when no AI provider is configured — the customer still gets an answer."""

    def __init__(self, metrics: MetricsSink | None = None) -> None:
        self._metrics = metrics or NullMetricsSink()

    async def compose(self, ctx: ReplyContext) -> ComposedReply:
        logger.warning("no AI gateway configured; replying with the fallback text")
        # Counted like any other unanswered turn (08 §2) — a misconfigured deployment shows up
        # in the same series as a provider outage instead of staying invisible.
        self._metrics.increment(
            AI_FAILURE,
            tenant_id=str(ctx.tenant_id),
            outlet_id=str(ctx.outlet_id),
            reason="AiGatewayNotConfigured",
        )
        return ComposedReply(fallback_text(ctx.detected_language))


class WhatsappReplyDispatcher:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        gateway: WhatsappGateway | None,
        throttle: ReplyThrottle,
        clock: Clock,
        ai: AiGateway | None = None,
        metrics: MetricsSink | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._gateway = gateway
        self._throttle = throttle
        self._clock = clock
        self._ai = ai
        self._metrics = metrics or NullMetricsSink()

    async def dispatch(self, ctx: ReplyContext) -> None:
        # The whole reply pipeline runs inside this context, so every line it logs — context
        # build, prompt, model call, send — is attributable to one outlet (E7-S1, 03 §9).
        with log_context(
            tenant_id=str(ctx.tenant_id),
            outlet_id=str(ctx.outlet_id),
            conversation_id=str(ctx.conversation_id),
        ):
            await self._dispatch(ctx)

    async def _dispatch(self, ctx: ReplyContext) -> None:
        if self._gateway is None:
            logger.warning("WUZAPI not configured; dropping reply for %s", ctx.customer_phone)
            return
        try:
            async with self._session_factory() as session:
                messages = SqlAlchemyMessageRepository(session)
                await SendWhatsappReply(
                    self._gateway,
                    messages,
                    self._throttle,
                    self._clock,
                    self._composer(session, messages),
                    metrics=self._metrics,
                ).execute(ctx)
                await session.commit()
        except Exception:
            logger.exception("reply dispatch failed for conversation %s", ctx.conversation_id)

    def _composer(
        self, session: AsyncSession, messages: SqlAlchemyMessageRepository
    ) -> ReplyComposer:
        if self._ai is None:
            return FallbackComposer(self._metrics)
        context_builder = BuildOutletContext(
            SqlAlchemyOutletRepository(session),
            SqlAlchemyBrandRepository(session),
            SqlAlchemyMenuRepository(session),
            SqlAlchemyFaqRepository(session),
            SqlAlchemyPromotionRepository(session),
            self._clock,
        )
        return GenerateAiReply(context_builder, messages, self._ai, metrics=self._metrics)
