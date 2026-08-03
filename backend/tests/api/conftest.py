"""API e2e harness — real FastAPI app wired to in-memory fakes via dependency overrides.

Runs without Postgres: repository providers are overridden with the fakes from tests.fakes,
and a real JwtTokenService (test secret) mints/decodes tokens so the auth path is exercised
end to end. Repository/DB integration is covered separately by tests/integration.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest

from app.api import deps
from app.application.ports.security import TokenClaims
from app.application.use_cases.messaging.build_outlet_context import BuildOutletContext
from app.application.use_cases.messaging.generate_reply import GenerateAiReply
from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.application.use_cases.messaging.send_reply import SendWhatsappReply
from app.domain.entities.user import User
from app.domain.value_objects.role import Role
from app.infrastructure.security.token_service import JwtTokenService
from app.main import create_app
from tests.fakes import (
    FakeAiGateway,
    FakeAnalyticsRepository,
    FakeBrandRepository,
    FakeClock,
    FakeConversationRepository,
    FakeFaqRepository,
    FakeHasher,
    FakeLoginThrottle,
    FakeMenuRepository,
    FakeMessageRepository,
    FakeMetricsSink,
    FakeOutletRepository,
    FakePromotionRepository,
    FakeReplyThrottle,
    FakeSecretGenerator,
    FakeTenantRepository,
    FakeUserRepository,
    FakeWebhookThrottle,
    FakeWhatsappGateway,
    FakeWhatsappInstanceRepository,
)

WEBHOOK_URL = "https://api.test/api/v1/webhooks/wuzapi"


async def _no_sleep(_seconds: float) -> None:
    """Collapse retry backoff so e2e tests never actually wait."""
    return None


class HarnessReplyDispatcher:
    """Runs the real reply use case against the harness fakes.

    Background tasks bypass ``dependency_overrides``, so the dispatcher itself is the seam the
    tests replace — the pipeline inside it (context → prompt → AI → send) stays the production
    one, with only the AI provider faked.
    """

    def __init__(
        self,
        gateway: FakeWhatsappGateway,
        messages: FakeMessageRepository,
        throttle: FakeReplyThrottle,
        ai: FakeAiGateway,
        outlets: FakeOutletRepository,
        brands: FakeBrandRepository,
        menus: FakeMenuRepository,
        faqs: FakeFaqRepository,
        promotions: FakePromotionRepository,
        metrics: FakeMetricsSink,
    ) -> None:
        self._gateway = gateway
        self._messages = messages
        self._throttle = throttle
        self._metrics = metrics
        self._composer = GenerateAiReply(
            BuildOutletContext(outlets, brands, menus, faqs, promotions, FakeClock()),
            messages,
            ai,
            sleep=_no_sleep,
            metrics=metrics,
        )
        self.dispatched: list[ReplyContext] = []

    async def dispatch(self, ctx: ReplyContext) -> None:
        self.dispatched.append(ctx)
        await SendWhatsappReply(
            self._gateway,
            self._messages,
            self._throttle,
            FakeClock(),
            self._composer,
            sleep=_no_sleep,
            metrics=self._metrics,
        ).execute(ctx)


@dataclass
class Harness:
    client: httpx.AsyncClient
    tenants: FakeTenantRepository
    brands: FakeBrandRepository
    outlets: FakeOutletRepository
    menus: FakeMenuRepository
    faqs: FakeFaqRepository
    promotions: FakePromotionRepository
    users: FakeUserRepository
    wa_instances: FakeWhatsappInstanceRepository
    wa_gateway: FakeWhatsappGateway
    ai: FakeAiGateway
    conversations: FakeConversationRepository
    messages: FakeMessageRepository
    analytics: FakeAnalyticsRepository
    reply_throttle: FakeReplyThrottle
    webhook_throttle: FakeWebhookThrottle
    dispatcher: HarnessReplyDispatcher
    metrics: FakeMetricsSink
    throttle: FakeLoginThrottle
    tokens: JwtTokenService

    def auth(self, user: User) -> dict[str, str]:
        claims = TokenClaims(user_id=user.id, role=user.role, tenant_id=user.tenant_id)
        token = self.tokens.issue_pair(claims).access_token
        return {"Authorization": f"Bearer {token}"}


def make_user(role: Role, tenant_id: uuid.UUID | None, email: str, password: str) -> User:
    return User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=email,
        password_hash=FakeHasher().hash(password),
        full_name=f"{role.value} user",
        role=role,
    )


@pytest.fixture
async def api() -> AsyncIterator[Harness]:
    tenants = FakeTenantRepository()
    brands = FakeBrandRepository()
    outlets = FakeOutletRepository()
    menus = FakeMenuRepository()
    faqs = FakeFaqRepository()
    promotions = FakePromotionRepository()
    users = FakeUserRepository()
    wa_instances = FakeWhatsappInstanceRepository()
    wa_gateway = FakeWhatsappGateway()
    ai = FakeAiGateway()
    conversations = FakeConversationRepository()
    messages = FakeMessageRepository()
    analytics = FakeAnalyticsRepository()
    reply_throttle = FakeReplyThrottle()
    webhook_throttle = FakeWebhookThrottle()
    metrics = FakeMetricsSink()
    dispatcher = HarnessReplyDispatcher(
        wa_gateway, messages, reply_throttle, ai, outlets, brands, menus, faqs, promotions, metrics
    )
    throttle = FakeLoginThrottle()
    tokens = JwtTokenService("test-secret-key-at-least-32-bytes-long", "HS256", 60, 14)

    app = create_app()
    app.dependency_overrides[deps.get_tenant_repo] = lambda: tenants
    app.dependency_overrides[deps.get_brand_repo] = lambda: brands
    app.dependency_overrides[deps.get_outlet_repo] = lambda: outlets
    app.dependency_overrides[deps.get_menu_repo] = lambda: menus
    app.dependency_overrides[deps.get_faq_repo] = lambda: faqs
    app.dependency_overrides[deps.get_promotion_repo] = lambda: promotions
    app.dependency_overrides[deps.get_user_repo] = lambda: users
    app.dependency_overrides[deps.get_wa_instance_repo] = lambda: wa_instances
    app.dependency_overrides[deps.get_whatsapp_gateway] = lambda: wa_gateway
    app.dependency_overrides[deps.get_conversation_repo] = lambda: conversations
    app.dependency_overrides[deps.get_message_repo] = lambda: messages
    app.dependency_overrides[deps.get_reply_dispatcher] = lambda: dispatcher
    app.dependency_overrides[deps.get_webhook_throttle] = lambda: webhook_throttle
    app.dependency_overrides[deps.get_metrics] = lambda: metrics
    app.dependency_overrides[deps.get_analytics_repo] = lambda: analytics
    app.dependency_overrides[deps.get_secret_generator] = lambda: FakeSecretGenerator()
    app.dependency_overrides[deps.get_webhook_url] = lambda: WEBHOOK_URL
    app.dependency_overrides[deps.get_throttle] = lambda: throttle
    app.dependency_overrides[deps.get_hasher] = lambda: FakeHasher()
    app.dependency_overrides[deps.get_token_service] = lambda: tokens
    app.dependency_overrides[deps.get_clock] = lambda: FakeClock()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield Harness(
            client,
            tenants,
            brands,
            outlets,
            menus,
            faqs,
            promotions,
            users,
            wa_instances,
            wa_gateway,
            ai,
            conversations,
            messages,
            analytics,
            reply_throttle,
            webhook_throttle,
            dispatcher,
            metrics,
            throttle,
            tokens,
        )
