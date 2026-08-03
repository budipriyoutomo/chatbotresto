"""Dependency injection: settings, DB session, repositories, and the authenticated context."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.metrics import MetricsSink
from app.application.ports.repositories import (
    AnalyticsRepository,
    BrandRepository,
    ConversationRepository,
    FaqRepository,
    MenuRepository,
    MessageRepository,
    OutletRepository,
    PromotionRepository,
    TenantRepository,
    UserRepository,
    WhatsappInstanceRepository,
)
from app.application.ports.security import (
    LoginThrottle,
    PasswordHasher,
    SecretGenerator,
    TokenService,
)
from app.application.ports.whatsapp import ReplyDispatcher, WebhookThrottle, WhatsappGateway
from app.application.use_cases.messaging.retention import AnonymizeOldConversations
from app.application.use_cases.whatsapp.monitoring import DetectStaleWhatsappInstances
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.errors import TokenInvalid
from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.db.repositories.analytics_repository import (
    SqlAlchemyAnalyticsRepository,
)
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.conversation_repository import (
    SqlAlchemyConversationRepository,
)
from app.infrastructure.db.repositories.faq_repository import SqlAlchemyFaqRepository
from app.infrastructure.db.repositories.menu_repository import SqlAlchemyMenuRepository
from app.infrastructure.db.repositories.message_repository import SqlAlchemyMessageRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.promotion_repository import SqlAlchemyPromotionRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository
from app.infrastructure.db.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.db.repositories.whatsapp_instance_repository import (
    SqlAlchemyWhatsappInstanceRepository,
)
from app.infrastructure.db.session import create_engine, create_session_factory, session_scope
from app.infrastructure.gateways.openrouter_client import OpenRouterGateway
from app.infrastructure.gateways.wuzapi_gateway import WuzapiGateway
from app.infrastructure.messaging.reply_dispatcher import WhatsappReplyDispatcher
from app.infrastructure.messaging.throttle import InMemoryFixedWindowThrottle
from app.infrastructure.observability.metrics import LoggingMetricsSink
from app.infrastructure.observability.stale_instance_monitor import StaleInstanceMonitor
from app.infrastructure.scheduling.periodic import PeriodicTask
from app.infrastructure.security.cipher import Cipher, build_cipher
from app.infrastructure.security.login_throttle import InMemoryLoginThrottle
from app.infrastructure.security.password_hasher import Argon2PasswordHasher
from app.infrastructure.security.secret_generator import UrlSafeSecretGenerator
from app.infrastructure.security.token_service import JwtTokenService

WEBHOOK_PATH = "/api/v1/webhooks/wuzapi"


@dataclass
class Container:
    """Process-wide singletons wired at startup and stored on ``app.state.container``."""

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    hasher: PasswordHasher
    tokens: TokenService
    throttle: LoginThrottle
    clock: Clock
    cipher: Cipher
    secrets: SecretGenerator
    # Optional so the app still boots without WUZAPI configured; the WhatsApp endpoints then
    # fail loudly (500) instead of the whole service refusing to start.
    whatsapp: WuzapiGateway | None
    # Optional too: without OpenRouter the pipeline still answers, with the fallback text.
    ai: OpenRouterGateway | None
    reply_dispatcher: ReplyDispatcher
    webhook_throttle: WebhookThrottle
    metrics: MetricsSink
    # Background watchdog for disconnected numbers (E7-S1 closing E6-S5); started by lifespan.
    stale_instance_monitor: StaleInstanceMonitor
    # Customer-data retention (PRD §12); also started by lifespan.
    retention_task: PeriodicTask


def build_container(settings: Settings) -> Container:
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    clock = SystemClock()
    whatsapp = (
        WuzapiGateway(settings.wuzapi_base_url, settings.wuzapi_admin_token)
        if settings.wuzapi_base_url
        else None
    )
    ai = (
        OpenRouterGateway(
            settings.openrouter_api_key,
            settings.openrouter_default_model,
            base_url=settings.openrouter_base_url,
        )
        if settings.openrouter_api_key and settings.openrouter_default_model
        else None
    )
    reply_throttle = InMemoryFixedWindowThrottle(
        max_hits=settings.reply_throttle_max,
        window_seconds=settings.reply_throttle_window_seconds,
    )
    metrics = LoggingMetricsSink()

    async def detect_stale() -> Sequence[WhatsappInstance]:
        # Its own session per round: this runs outside any request, and a session held for the
        # life of the process would go stale.
        async with session_factory() as session:
            return await DetectStaleWhatsappInstances(
                SqlAlchemyWhatsappInstanceRepository(
                    session, build_cipher(settings.encryption_key)
                ),
                clock,
                threshold_seconds=settings.stale_instance_threshold_seconds,
            ).execute()

    async def anonymize_old_conversations() -> None:
        # Its own session and its own transaction per round: this runs outside any request.
        async with session_factory() as session:
            await AnonymizeOldConversations(
                SqlAlchemyConversationRepository(session),
                clock,
                retention_days=settings.conversation_retention_days,
                batch_size=settings.retention_batch_size,
                metrics=metrics,
            ).execute()
            await session.commit()

    return Container(
        metrics=metrics,
        retention_task=PeriodicTask(
            "conversation retention",
            anonymize_old_conversations,
            interval_seconds=settings.retention_check_interval_seconds,
        ),
        webhook_throttle=InMemoryFixedWindowThrottle(
            max_hits=settings.webhook_throttle_max,
            window_seconds=settings.webhook_throttle_window_seconds,
        ),
        stale_instance_monitor=StaleInstanceMonitor(
            detect_stale,
            metrics,
            interval_seconds=settings.stale_instance_check_interval_seconds,
        ),
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        hasher=Argon2PasswordHasher(),
        tokens=JwtTokenService(
            secret_key=settings.secret_key,
            algorithm=settings.jwt_algorithm,
            access_expire_minutes=settings.access_token_expire_minutes,
            refresh_expire_days=settings.refresh_token_expire_days,
        ),
        throttle=InMemoryLoginThrottle(
            max_failures=settings.login_max_failures,
            window_seconds=settings.login_window_seconds,
        ),
        clock=clock,
        cipher=build_cipher(settings.encryption_key),
        secrets=UrlSafeSecretGenerator(),
        whatsapp=whatsapp,
        ai=ai,
        reply_dispatcher=WhatsappReplyDispatcher(
            session_factory, whatsapp, reply_throttle, clock, ai, metrics
        ),
    )


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


def get_settings_dep() -> Settings:
    return get_settings()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async for session in session_scope(get_container(request).session_factory):
        yield session


def get_clock(request: Request) -> Clock:
    return get_container(request).clock


def get_hasher(request: Request) -> PasswordHasher:
    return get_container(request).hasher


def get_token_service(request: Request) -> TokenService:
    return get_container(request).tokens


def get_throttle(request: Request) -> LoginThrottle:
    return get_container(request).throttle


def get_tenant_repo(session: AsyncSession = Depends(get_session)) -> TenantRepository:
    return SqlAlchemyTenantRepository(session)


def get_brand_repo(session: AsyncSession = Depends(get_session)) -> BrandRepository:
    return SqlAlchemyBrandRepository(session)


def get_outlet_repo(session: AsyncSession = Depends(get_session)) -> OutletRepository:
    return SqlAlchemyOutletRepository(session)


def get_menu_repo(session: AsyncSession = Depends(get_session)) -> MenuRepository:
    return SqlAlchemyMenuRepository(session)


def get_faq_repo(session: AsyncSession = Depends(get_session)) -> FaqRepository:
    return SqlAlchemyFaqRepository(session)


def get_promotion_repo(session: AsyncSession = Depends(get_session)) -> PromotionRepository:
    return SqlAlchemyPromotionRepository(session)


def get_user_repo(session: AsyncSession = Depends(get_session)) -> UserRepository:
    return SqlAlchemyUserRepository(session)


def get_wa_instance_repo(
    request: Request, session: AsyncSession = Depends(get_session)
) -> WhatsappInstanceRepository:
    return SqlAlchemyWhatsappInstanceRepository(session, get_container(request).cipher)


def get_conversation_repo(session: AsyncSession = Depends(get_session)) -> ConversationRepository:
    return SqlAlchemyConversationRepository(session)


def get_message_repo(session: AsyncSession = Depends(get_session)) -> MessageRepository:
    return SqlAlchemyMessageRepository(session)


def get_secret_generator(request: Request) -> SecretGenerator:
    return get_container(request).secrets


def get_whatsapp_gateway(request: Request) -> WhatsappGateway:
    gateway = get_container(request).whatsapp
    if gateway is None:
        raise RuntimeError("WUZAPI_BASE_URL is not configured")
    return gateway


def get_reply_dispatcher(request: Request) -> ReplyDispatcher:
    return get_container(request).reply_dispatcher


def get_webhook_throttle(request: Request) -> WebhookThrottle:
    return get_container(request).webhook_throttle


def get_metrics(request: Request) -> MetricsSink:
    return get_container(request).metrics


def get_analytics_repo(session: AsyncSession = Depends(get_session)) -> AnalyticsRepository:
    return SqlAlchemyAnalyticsRepository(session)


def get_db_probe(request: Request) -> Callable[[], Awaitable[None]]:
    """A no-argument DB liveness check for /healthz (09 §6).

    Uses the engine directly rather than a request-scoped session: the probe must answer even
    when the session machinery is what is broken.
    """
    engine = get_container(request).engine

    async def probe() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    return probe


def get_webhook_url(request: Request) -> str:
    """Absolute URL WUZAPI posts inbound events to — must be reachable from the provider."""
    return get_container(request).settings.public_base_url.rstrip("/") + WEBHOOK_PATH


async def get_current_context(
    request: Request,
    tokens: TokenService = Depends(get_token_service),
    users: UserRepository = Depends(get_user_repo),
) -> RequestContext:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise TokenInvalid("missing bearer token")
    claims = tokens.decode_access(token)
    user = await users.get(claims.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise TokenInvalid("user no longer valid")
    ctx = RequestContext(
        user_id=user.id,
        role=user.role,
        tenant_id=user.tenant_id,
        brand_ids=await users.brand_ids_for(user.id),
        outlet_ids=await users.outlet_ids_for(user.id),
    )
    # Stashed for the audit middleware (15 §4), which runs outside the dependency's task and
    # so cannot read a contextvar set here.
    request.state.auth = ctx
    return ctx
