"""In-memory fakes for application-layer unit tests (no I/O, no DB)."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.ports.ai import AiCompletion, AiMessage
from app.application.ports.repositories import (
    AnalyticsWindow,
    ConversationFilters,
    DailyAnalytics,
    FaqFilters,
    MenuFilters,
    OutletAnalytics,
    PromotionFilters,
)
from app.application.ports.security import TokenClaims, TokenPair
from app.application.ports.whatsapp import GatewayInstance, PairingCode
from app.domain.entities.brand import Brand
from app.domain.entities.conversation import Conversation
from app.domain.entities.faq import Faq
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.message import Message
from app.domain.entities.outlet import Outlet
from app.domain.entities.promotion import Promotion
from app.domain.entities.tenant import Tenant
from app.domain.entities.user import User
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.errors import (
    AiGenerationFailed,
    RateLimitExceeded,
    TokenInvalid,
    WhatsappGatewayUnavailable,
)
from app.domain.value_objects.whatsapp_status import WhatsappStatus


class FakeClock:
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 7, 22, 9, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now


class FakeHasher:
    def hash(self, password: str) -> str:
        return f"hashed::{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == f"hashed::{password}"


class FakeTokenService:
    def __init__(self) -> None:
        self._tokens: dict[str, tuple[str, TokenClaims]] = {}
        self._counter = itertools.count()

    def _mint(self, kind: str, claims: TokenClaims) -> str:
        token = f"{kind}-{next(self._counter)}"
        self._tokens[token] = (kind, claims)
        return token

    def issue_pair(self, claims: TokenClaims) -> TokenPair:
        return TokenPair(
            access_token=self._mint("access", claims),
            refresh_token=self._mint("refresh", claims),
            expires_in=3600,
        )

    def decode_access(self, token: str) -> TokenClaims:
        return self._decode("access", token)

    def decode_refresh(self, token: str) -> TokenClaims:
        return self._decode("refresh", token)

    def _decode(self, expected: str, token: str) -> TokenClaims:
        entry = self._tokens.get(token)
        if entry is None or entry[0] != expected:
            raise TokenInvalid("bad token")
        return entry[1]


class FakeLoginThrottle:
    def __init__(self, limit: int = 5) -> None:
        self._failures: dict[str, int] = {}
        self._limit = limit

    def check(self, key: str) -> None:
        if self._failures.get(key, 0) >= self._limit:
            raise RateLimitExceeded("too many login attempts")

    def record_failure(self, key: str) -> None:
        self._failures[key] = self._failures.get(key, 0) + 1

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


class FakeUserRepository:
    def __init__(self, users: list[User] | None = None) -> None:
        self._by_id: dict[UUID, User] = {}
        self.brand_assignments: dict[UUID, set[UUID]] = {}
        self.outlet_assignments: dict[UUID, set[UUID]] = {}
        for user in users or []:
            self._by_id[user.id] = user

    async def add(self, user: User) -> User:
        self._by_id[user.id] = user
        return user

    async def get(self, user_id: UUID) -> User | None:
        u = self._by_id.get(user_id)
        return u if u is not None and u.deleted_at is None else None

    async def get_in_tenant(self, tenant_id: UUID, user_id: UUID) -> User | None:
        u = await self.get(user_id)
        return u if u is not None and u.tenant_id == tenant_id else None

    async def get_by_email(self, email: str) -> User | None:
        return next(
            (u for u in self._by_id.values() if u.email == email and u.deleted_at is None), None
        )

    async def list(self, tenant_id: UUID, limit: int, offset: int) -> tuple[list[User], int]:
        rows = [
            u for u in self._by_id.values() if u.tenant_id == tenant_id and u.deleted_at is None
        ]
        return rows[offset : offset + limit], len(rows)

    async def update(self, user: User) -> User:
        self._by_id[user.id] = user
        return user

    async def set_brand_assignments(self, user_id: UUID, brand_ids: frozenset[UUID]) -> None:
        self.brand_assignments[user_id] = set(brand_ids)

    async def set_outlet_assignments(self, user_id: UUID, outlet_ids: frozenset[UUID]) -> None:
        self.outlet_assignments[user_id] = set(outlet_ids)

    async def touch_last_login(self, user_id: UUID, when: datetime) -> None:
        user = self._by_id.get(user_id)
        if user is not None:
            user.last_login_at = when

    async def brand_ids_for(self, user_id: UUID) -> frozenset[UUID]:
        return frozenset(self.brand_assignments.get(user_id, set()))

    async def outlet_ids_for(self, user_id: UUID) -> frozenset[UUID]:
        return frozenset(self.outlet_assignments.get(user_id, set()))


class FakeTenantRepository:
    def __init__(self, tenants: list[Tenant] | None = None) -> None:
        self._by_id: dict[UUID, Tenant] = {t.id: t for t in tenants or []}

    async def add(self, tenant: Tenant) -> Tenant:
        self._by_id[tenant.id] = tenant
        return tenant

    async def get(self, tenant_id: UUID) -> Tenant | None:
        t = self._by_id.get(tenant_id)
        return t if t is not None and t.deleted_at is None else None

    async def get_by_slug(self, slug: str) -> Tenant | None:
        return next(
            (t for t in self._by_id.values() if t.slug == slug and t.deleted_at is None), None
        )

    async def list(self, limit: int, offset: int) -> tuple[list[Tenant], int]:
        rows = [t for t in self._by_id.values() if t.deleted_at is None]
        return rows[offset : offset + limit], len(rows)

    async def update(self, tenant: Tenant) -> Tenant:
        self._by_id[tenant.id] = tenant
        return tenant


class FakeBrandRepository:
    def __init__(self, brands: list[Brand] | None = None) -> None:
        self._by_id: dict[UUID, Brand] = {b.id: b for b in brands or []}

    async def add(self, brand: Brand) -> Brand:
        self._by_id[brand.id] = brand
        return brand

    async def get(self, tenant_id: UUID, brand_id: UUID) -> Brand | None:
        b = self._by_id.get(brand_id)
        if b is None or b.deleted_at is not None or b.tenant_id != tenant_id:
            return None
        return b

    async def get_by_id(self, brand_id: UUID) -> Brand | None:
        b = self._by_id.get(brand_id)
        return b if b is not None and b.deleted_at is None else None

    async def get_by_slug(self, tenant_id: UUID, slug: str) -> Brand | None:
        return next(
            (
                b
                for b in self._by_id.values()
                if b.tenant_id == tenant_id and b.slug == slug and b.deleted_at is None
            ),
            None,
        )

    async def list(
        self, tenant_id: UUID, limit: int, offset: int, *, only_ids: frozenset[UUID] | None = None
    ) -> tuple[list[Brand], int]:
        rows = [
            b for b in self._by_id.values() if b.tenant_id == tenant_id and b.deleted_at is None
        ]
        if only_ids is not None:
            rows = [b for b in rows if b.id in only_ids]
        return rows[offset : offset + limit], len(rows)

    async def update(self, tenant_id: UUID, brand: Brand) -> Brand:
        self._by_id[brand.id] = brand
        return brand


class FakeOutletRepository:
    def __init__(self, outlets: list[Outlet] | None = None) -> None:
        self._by_id: dict[UUID, Outlet] = {o.id: o for o in outlets or []}

    async def add(self, outlet: Outlet) -> Outlet:
        self._by_id[outlet.id] = outlet
        return outlet

    async def get(self, tenant_id: UUID, outlet_id: UUID) -> Outlet | None:
        o = self._by_id.get(outlet_id)
        if o is None or o.deleted_at is not None or o.tenant_id != tenant_id:
            return None
        return o

    async def get_by_id(self, outlet_id: UUID) -> Outlet | None:
        o = self._by_id.get(outlet_id)
        return o if o is not None and o.deleted_at is None else None

    async def get_by_slug(self, tenant_id: UUID, brand_id: UUID, slug: str) -> Outlet | None:
        return next(
            (
                o
                for o in self._by_id.values()
                if o.tenant_id == tenant_id
                and o.brand_id == brand_id
                and o.slug == slug
                and o.deleted_at is None
            ),
            None,
        )

    async def list(
        self,
        tenant_id: UUID,
        brand_id: UUID | None,
        limit: int,
        offset: int,
        *,
        only_brand_ids: frozenset[UUID] | None = None,
        only_ids: frozenset[UUID] | None = None,
    ) -> tuple[list[Outlet], int]:
        rows = [
            o
            for o in self._by_id.values()
            if o.tenant_id == tenant_id
            and o.deleted_at is None
            and (brand_id is None or o.brand_id == brand_id)
            and (only_brand_ids is None or o.brand_id in only_brand_ids)
            and (only_ids is None or o.id in only_ids)
        ]
        return rows[offset : offset + limit], len(rows)

    async def update(self, tenant_id: UUID, outlet: Outlet) -> Outlet:
        self._by_id[outlet.id] = outlet
        return outlet


class FakeMenuRepository:
    """Mirrors SqlAlchemyMenuRepository: tenant-scoped, soft-delete aware, ordered by name."""

    def __init__(self, items: list[MenuItem] | None = None) -> None:
        self._by_id: dict[UUID, MenuItem] = {i.id: i for i in items or []}

    async def add(self, item: MenuItem) -> MenuItem:
        self._by_id[item.id] = item
        return item

    async def get(self, tenant_id: UUID, menu_id: UUID) -> MenuItem | None:
        item = self._by_id.get(menu_id)
        if item is None or item.deleted_at is not None or item.tenant_id != tenant_id:
            return None
        return item

    async def get_by_id(self, menu_id: UUID) -> MenuItem | None:
        item = self._by_id.get(menu_id)
        return item if item is not None and item.deleted_at is None else None

    async def list(
        self, tenant_id: UUID, filters: MenuFilters, limit: int, offset: int
    ) -> tuple[list[MenuItem], int]:
        rows = [
            i
            for i in self._by_id.values()
            if i.tenant_id == tenant_id
            and i.deleted_at is None
            and (filters.brand_id is None or i.brand_id == filters.brand_id)
            and (filters.outlet_id is None or i.outlet_id == filters.outlet_id)
            and (filters.category is None or i.category == filters.category)
            and (filters.is_available is None or i.is_available is filters.is_available)
            and (filters.search is None or filters.search.casefold() in i.name.casefold())
        ]
        rows.sort(key=lambda i: i.name)
        return rows[offset : offset + limit], len(rows)

    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[MenuItem]:
        return [
            i
            for i in self._by_id.values()
            if i.tenant_id == tenant_id
            and i.brand_id == brand_id
            and i.deleted_at is None
            and i.outlet_id in (None, outlet_id)
        ]

    async def update(self, tenant_id: UUID, item: MenuItem) -> MenuItem:
        self._by_id[item.id] = item
        return item


class FakeFaqRepository:
    def __init__(self, faqs: list[Faq] | None = None) -> None:
        self._by_id: dict[UUID, Faq] = {f.id: f for f in faqs or []}

    async def add(self, faq: Faq) -> Faq:
        self._by_id[faq.id] = faq
        return faq

    async def get(self, tenant_id: UUID, faq_id: UUID) -> Faq | None:
        faq = self._by_id.get(faq_id)
        if faq is None or faq.deleted_at is not None or faq.tenant_id != tenant_id:
            return None
        return faq

    async def get_by_id(self, faq_id: UUID) -> Faq | None:
        faq = self._by_id.get(faq_id)
        return faq if faq is not None and faq.deleted_at is None else None

    async def list(
        self, tenant_id: UUID, filters: FaqFilters, limit: int, offset: int
    ) -> tuple[list[Faq], int]:
        rows = [
            f
            for f in self._by_id.values()
            if f.tenant_id == tenant_id
            and f.deleted_at is None
            and (filters.brand_id is None or f.brand_id == filters.brand_id)
            and (filters.outlet_id is None or f.outlet_id == filters.outlet_id)
            and (filters.is_active is None or f.is_active is filters.is_active)
        ]
        rows.sort(key=lambda f: f.sort_order)
        return rows[offset : offset + limit], len(rows)

    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[Faq]:
        rows = [
            f
            for f in self._by_id.values()
            if f.tenant_id == tenant_id
            and f.brand_id == brand_id
            and f.deleted_at is None
            and f.outlet_id in (None, outlet_id)
        ]
        rows.sort(key=lambda f: f.sort_order)
        return rows

    async def update(self, tenant_id: UUID, faq: Faq) -> Faq:
        self._by_id[faq.id] = faq
        return faq


class FakePromotionRepository:
    def __init__(self, promotions: list[Promotion] | None = None) -> None:
        self._by_id: dict[UUID, Promotion] = {p.id: p for p in promotions or []}

    async def add(self, promotion: Promotion) -> Promotion:
        self._by_id[promotion.id] = promotion
        return promotion

    async def get(self, tenant_id: UUID, promotion_id: UUID) -> Promotion | None:
        promo = self._by_id.get(promotion_id)
        if promo is None or promo.deleted_at is not None or promo.tenant_id != tenant_id:
            return None
        return promo

    async def get_by_id(self, promotion_id: UUID) -> Promotion | None:
        promo = self._by_id.get(promotion_id)
        return promo if promo is not None and promo.deleted_at is None else None

    async def list(
        self, tenant_id: UUID, filters: PromotionFilters, limit: int, offset: int
    ) -> tuple[list[Promotion], int]:
        rows = [
            p
            for p in self._by_id.values()
            if p.tenant_id == tenant_id
            and p.deleted_at is None
            and (filters.brand_id is None or p.brand_id == filters.brand_id)
            and (filters.outlet_id is None or p.outlet_id == filters.outlet_id)
            and (
                filters.active is None
                or filters.running_at is None
                or p.is_running_at(filters.running_at) is filters.active
            )
        ]
        rows.sort(key=lambda p: p.starts_at, reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[Promotion]:
        return [
            p
            for p in self._by_id.values()
            if p.tenant_id == tenant_id
            and p.brand_id == brand_id
            and p.deleted_at is None
            and p.outlet_id in (None, outlet_id)
        ]

    async def update(self, tenant_id: UUID, promotion: Promotion) -> Promotion:
        self._by_id[promotion.id] = promotion
        return promotion


class FakeWhatsappInstanceRepository:
    def __init__(self, instances: list[WhatsappInstance] | None = None) -> None:
        self._by_id: dict[UUID, WhatsappInstance] = {i.id: i for i in instances or []}

    async def add(self, instance: WhatsappInstance) -> WhatsappInstance:
        self._by_id[instance.id] = instance
        return instance

    async def get(self, tenant_id: UUID, instance_id: UUID) -> WhatsappInstance | None:
        i = self._by_id.get(instance_id)
        return i if i is not None and i.tenant_id == tenant_id else None

    async def get_by_id(self, instance_id: UUID) -> WhatsappInstance | None:
        return self._by_id.get(instance_id)

    async def get_by_outlet(self, outlet_id: UUID) -> WhatsappInstance | None:
        return next((i for i in self._by_id.values() if i.outlet_id == outlet_id), None)

    async def get_by_phone_number(self, phone_number: str) -> WhatsappInstance | None:
        return next((i for i in self._by_id.values() if i.phone_number == phone_number), None)

    async def get_by_wuzapi_instance_id(self, wuzapi_instance_id: str) -> WhatsappInstance | None:
        return next(
            (i for i in self._by_id.values() if i.wuzapi_instance_id == wuzapi_instance_id), None
        )

    async def list(
        self, tenant_id: UUID, outlet_id: UUID | None, limit: int, offset: int
    ) -> tuple[list[WhatsappInstance], int]:
        rows = [
            i
            for i in self._by_id.values()
            if i.tenant_id == tenant_id and (outlet_id is None or i.outlet_id == outlet_id)
        ]
        return rows[offset : offset + limit], len(rows)

    async def list_disconnected_before(self, cutoff: datetime) -> Sequence[WhatsappInstance]:
        return [
            i
            for i in self._by_id.values()
            if i.status is not WhatsappStatus.CONNECTED
            and (i.last_connected_at is None or i.last_connected_at < cutoff)
        ]

    async def update(self, tenant_id: UUID, instance: WhatsappInstance) -> WhatsappInstance:
        self._by_id[instance.id] = instance
        return instance

    async def delete(self, tenant_id: UUID, instance_id: UUID) -> None:
        self._by_id.pop(instance_id, None)


class FakeWhatsappGateway:
    """Records calls so tests can assert the outbound contract without HTTP."""

    def __init__(
        self, *, status: str = "disconnected", fail: bool = False, fail_send_times: int = 0
    ) -> None:
        self.status = status
        self.fail = fail
        # Number of initial send_text attempts to fail before succeeding (retry/backoff tests).
        self.fail_send_times = fail_send_times
        self.created: list[dict[str, str]] = []
        self.deleted: list[str] = []
        self.qr_requests: list[str] = []
        self.sent: list[dict[str, str]] = []
        self._send_attempts = 0
        self._counter = itertools.count(1)

    def _guard(self) -> None:
        if self.fail:
            raise WhatsappGatewayUnavailable("wuzapi unreachable")

    async def create_instance(
        self, *, label: str, webhook_url: str, webhook_secret: str
    ) -> GatewayInstance:
        self._guard()
        self.created.append(
            {"label": label, "webhook_url": webhook_url, "webhook_secret": webhook_secret}
        )
        n = next(self._counter)
        return GatewayInstance(instance_id=f"wz-{n}", token=f"tok-{n}")

    async def request_pairing_qr(self, *, instance_id: str, token: str) -> PairingCode:
        self._guard()
        self.qr_requests.append(instance_id)
        return PairingCode(qr_base64="QR==", expires_in=60)

    async def fetch_status(self, *, instance_id: str, token: str) -> str:
        self._guard()
        return self.status

    async def delete_instance(self, *, instance_id: str, token: str) -> None:
        self._guard()
        self.deleted.append(instance_id)

    async def send_text(self, *, instance_id: str, token: str, to: str, text: str) -> str | None:
        self._guard()
        self._send_attempts += 1
        if self._send_attempts <= self.fail_send_times:
            raise WhatsappGatewayUnavailable("send failed")
        self.sent.append({"instance_id": instance_id, "to": to, "text": text})
        return f"out-{self._send_attempts}"


class FakeReplyThrottle:
    def __init__(self, *, allow: bool = True) -> None:
        self._allow = allow
        self.calls: list[str] = []

    def allow(self, customer_phone: str, /) -> bool:
        self.calls.append(customer_phone)
        return self._allow


class FakeWebhookThrottle:
    """Per-instance webhook cap (07 §8). Records the keys it was asked about.

    ``allow_next`` is public so an e2e test can close the gate on an already-wired harness.
    """

    def __init__(self, *, allow: bool = True) -> None:
        self.allow_next = allow
        self.keys: list[str] = []

    def allow(self, instance_id: str, /) -> bool:
        self.keys.append(instance_id)
        return self.allow_next


class FakeConversationRepository:
    def __init__(self, conversations: list[Conversation] | None = None) -> None:
        self._by_id: dict[UUID, Conversation] = {c.id: c for c in conversations or []}

    async def add(self, conversation: Conversation) -> Conversation:
        self._by_id[conversation.id] = conversation
        return conversation

    async def get(self, tenant_id: UUID, conversation_id: UUID) -> Conversation | None:
        c = self._by_id.get(conversation_id)
        return c if c is not None and c.tenant_id == tenant_id else None

    async def get_by_outlet_and_phone(
        self, tenant_id: UUID, outlet_id: UUID, customer_phone: str
    ) -> Conversation | None:
        return next(
            (
                c
                for c in self._by_id.values()
                if c.tenant_id == tenant_id
                and c.outlet_id == outlet_id
                and c.customer_phone == customer_phone
            ),
            None,
        )

    async def update(self, tenant_id: UUID, conversation: Conversation) -> Conversation:
        self._by_id[conversation.id] = conversation
        return conversation

    async def list_for_anonymization(self, cutoff: datetime, limit: int) -> list[Conversation]:
        rows = [
            c
            for c in self._by_id.values()
            if c.anonymized_at is None
            and c.last_message_at is not None
            and c.last_message_at < cutoff
        ]
        return rows[:limit]

    async def anonymize(self, conversation: Conversation) -> None:
        self._by_id[conversation.id] = conversation

    async def list(
        self,
        tenant_id: UUID,
        filters: ConversationFilters,
        limit: int,
        offset: int,
        *,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> tuple[list[Conversation], int]:
        rows = [c for c in self._by_id.values() if c.tenant_id == tenant_id]
        if filters.outlet_id is not None:
            rows = [c for c in rows if c.outlet_id == filters.outlet_id]
        if filters.status is not None:
            rows = [c for c in rows if c.status == filters.status]
        if filters.search:
            needle = filters.search.lower()
            rows = [
                c
                for c in rows
                if needle in c.customer_phone.lower()
                or (c.customer_name or "").lower().find(needle) >= 0
            ]
        if only_outlet_ids is not None:
            rows = [c for c in rows if c.outlet_id in only_outlet_ids]
        rows.sort(key=lambda c: (c.last_message_at is not None, c.last_message_at), reverse=True)
        return rows[offset : offset + limit], len(rows)


class FakeMessageRepository:
    def __init__(self, messages: list[Message] | None = None) -> None:
        self.messages: list[Message] = list(messages or [])

    async def add(self, message: Message) -> Message:
        self.messages.append(message)
        return message

    async def exists_by_wa_message_id(self, wa_message_id: str) -> bool:
        return any(m.wa_message_id == wa_message_id for m in self.messages)

    async def list_recent(
        self, tenant_id: UUID, conversation_id: UUID, limit: int
    ) -> Sequence[Message]:
        rows = self._thread(tenant_id, conversation_id)
        return rows[-limit:]

    async def list_for_conversation(
        self, tenant_id: UUID, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], int]:
        rows = self._thread(tenant_id, conversation_id)
        return rows[offset : offset + limit], len(rows)

    def _thread(self, tenant_id: UUID, conversation_id: UUID) -> list[Message]:
        return [
            m
            for m in self.messages
            if m.tenant_id == tenant_id and m.conversation_id == conversation_id
        ]


class FakeAiGateway:
    """Records the prompt it was handed so tests can assert the contract without HTTP."""

    def __init__(
        self,
        *,
        text: str = "Kami buka 09.00-22.00 setiap hari.",
        model: str = "fake/model-1",
        latency_ms: int = 42,
        fail: bool = False,
        fail_times: int = 0,
    ) -> None:
        self.text = text
        self.model = model
        self.latency_ms = latency_ms
        self.fail = fail
        # Transient failures: the first `fail_times` calls raise, the rest succeed (E5-S5 retry).
        self.fail_times = fail_times
        self.calls: list[list[AiMessage]] = []
        self.params: list[tuple[float, int]] = []

    async def complete(
        self, messages: Sequence[AiMessage], *, temperature: float, max_tokens: int
    ) -> AiCompletion:
        self.calls.append(list(messages))
        self.params.append((temperature, max_tokens))
        if self.fail or len(self.calls) <= self.fail_times:
            raise AiGenerationFailed("model unavailable")
        return AiCompletion(text=self.text, model=self.model, latency_ms=self.latency_ms)


class FakeMetricsSink:
    """Records telemetry so tests can assert it without a real sink (E5-S5, E7-S1)."""

    def __init__(self) -> None:
        self.counters: list[tuple[str, dict[str, str]]] = []
        self.measurements: list[tuple[str, float, dict[str, str]]] = []

    def increment(self, metric: str, **tags: str) -> None:
        self.counters.append((metric, dict(tags)))

    def observe(self, metric: str, value: float, **tags: str) -> None:
        self.measurements.append((metric, value, dict(tags)))

    def names(self) -> list[str]:
        return [name for name, _ in self.counters]


class FakeSecretGenerator:
    def __init__(self, value: str = "whsec-fixed") -> None:
        self._value = value
        self._counter = itertools.count(1)

    def generate(self) -> str:
        return f"{self._value}-{next(self._counter)}"


def make_tenant(slug: str = "grup-resto", **kw: object) -> Tenant:
    return Tenant(id=kw.pop("id", uuid4()), name=kw.pop("name", "Grup Resto"), slug=slug, **kw)  # type: ignore[arg-type]


class FakeAnalyticsRepository:
    """In-memory stand-in for the analytics aggregates (E7-S6).

    Records the scope it was asked for, because "which outlets did this query cover" is the
    property the RBAC tests care about.
    """

    def __init__(self, rows: list[OutletAnalytics] | None = None) -> None:
        self.rows = rows or []
        self.daily: list[DailyAnalytics] = []
        self.scopes: list[frozenset[UUID] | None] = []

    async def outlet_summary(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        *,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> list[OutletAnalytics]:
        self.scopes.append(only_outlet_ids)
        if only_outlet_ids is None:
            return list(self.rows)
        return [r for r in self.rows if r.outlet_id in only_outlet_ids]

    async def daily_series(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        *,
        outlet_id: UUID | None = None,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> list[DailyAnalytics]:
        self.scopes.append(only_outlet_ids)
        return list(self.daily)
