"""Repository ports (Protocols). Implemented in infrastructure with SQLAlchemy.

Every method that reads tenant-scoped data demands the scope explicitly in its signature —
there is no unscoped "find all" (14 §3 lapisan 2). Tenants are the root resource and are
managed only by super_admin, so their repository is scoped at the platform level.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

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


class TenantRepository(Protocol):
    async def add(self, tenant: Tenant) -> Tenant: ...
    async def get(self, tenant_id: UUID) -> Tenant | None: ...
    async def get_by_slug(self, slug: str) -> Tenant | None: ...
    async def list(self, limit: int, offset: int) -> tuple[list[Tenant], int]: ...
    async def update(self, tenant: Tenant) -> Tenant: ...


class BrandRepository(Protocol):
    async def add(self, brand: Brand) -> Brand: ...
    async def get(self, tenant_id: UUID, brand_id: UUID) -> Brand | None: ...
    # Platform-scoped single-row lookup — used only on the super_admin path (cross-tenant role).
    async def get_by_id(self, brand_id: UUID) -> Brand | None: ...
    async def get_by_slug(self, tenant_id: UUID, slug: str) -> Brand | None: ...
    async def list(
        self, tenant_id: UUID, limit: int, offset: int, *, only_ids: frozenset[UUID] | None = None
    ) -> tuple[list[Brand], int]:
        """``only_ids`` narrows the page to a brand_manager's assignments (E2-S5, 15 §2).

        None means no narrowing; an empty set means *nothing is visible* and must return an
        empty page — collapsing the two would hand an unassigned manager the whole tenant.
        """
        ...

    async def update(self, tenant_id: UUID, brand: Brand) -> Brand: ...


class OutletRepository(Protocol):
    async def add(self, outlet: Outlet) -> Outlet: ...
    async def get(self, tenant_id: UUID, outlet_id: UUID) -> Outlet | None: ...
    # Platform-scoped single-row lookup — used only on the super_admin path (cross-tenant role).
    async def get_by_id(self, outlet_id: UUID) -> Outlet | None: ...
    async def get_by_slug(self, tenant_id: UUID, brand_id: UUID, slug: str) -> Outlet | None:
        """Tenant-filtered like every other read (AGENTS §7 #1): the brand already implies
        the tenant, but the filter belongs in the signature so it cannot be forgotten by a
        future caller that resolves the brand id some other way."""
        ...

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
        """``only_brand_ids``/``only_ids`` narrow the page to a BM's or OM's assignments
        (E2-S5, 15 §2). None means no narrowing; an empty set means nothing is visible."""
        ...

    async def update(self, tenant_id: UUID, outlet: Outlet) -> Outlet: ...


@dataclass(frozen=True)
class MenuFilters:
    """Optional narrowing for GET /menus (07 §4) — never a substitute for the tenant scope."""

    brand_id: UUID | None = None
    outlet_id: UUID | None = None
    category: str | None = None
    is_available: bool | None = None
    search: str | None = None


@dataclass(frozen=True)
class FaqFilters:
    brand_id: UUID | None = None
    outlet_id: UUID | None = None
    is_active: bool | None = None


@dataclass(frozen=True)
class PromotionFilters:
    """``active`` is evaluated against ``running_at``, which the use case fills from the Clock.

    Both promo bounds are absolute instants (TIMESTAMPTZ), so no timezone conversion belongs
    here; the outlet timezone only governs how an operator's local input was stored (07 §4).
    """

    brand_id: UUID | None = None
    outlet_id: UUID | None = None
    active: bool | None = None
    running_at: datetime | None = None


class MenuRepository(Protocol):
    async def add(self, item: MenuItem) -> MenuItem: ...
    async def get(self, tenant_id: UUID, menu_id: UUID) -> MenuItem | None: ...
    # Platform-scoped single-row lookup — used only on the super_admin path (cross-tenant role).
    async def get_by_id(self, menu_id: UUID) -> MenuItem | None: ...
    async def list(
        self, tenant_id: UUID, filters: MenuFilters, limit: int, offset: int
    ) -> tuple[list[MenuItem], int]: ...
    # Context Builder (E5-S1): brand defaults + this outlet's own rows, unpaged. Override
    # resolution happens in the domain afterwards (14 §5) — the query returns both versions.
    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[MenuItem]: ...
    async def update(self, tenant_id: UUID, item: MenuItem) -> MenuItem: ...


class FaqRepository(Protocol):
    async def add(self, faq: Faq) -> Faq: ...
    async def get(self, tenant_id: UUID, faq_id: UUID) -> Faq | None: ...
    async def get_by_id(self, faq_id: UUID) -> Faq | None: ...
    async def list(
        self, tenant_id: UUID, filters: FaqFilters, limit: int, offset: int
    ) -> tuple[list[Faq], int]: ...
    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[Faq]: ...
    async def update(self, tenant_id: UUID, faq: Faq) -> Faq: ...


class PromotionRepository(Protocol):
    async def add(self, promotion: Promotion) -> Promotion: ...
    async def get(self, tenant_id: UUID, promotion_id: UUID) -> Promotion | None: ...
    async def get_by_id(self, promotion_id: UUID) -> Promotion | None: ...
    async def list(
        self, tenant_id: UUID, filters: PromotionFilters, limit: int, offset: int
    ) -> tuple[list[Promotion], int]: ...
    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[Promotion]: ...
    async def update(self, tenant_id: UUID, promotion: Promotion) -> Promotion: ...


class WhatsappInstanceRepository(Protocol):
    async def add(self, instance: WhatsappInstance) -> WhatsappInstance: ...
    async def get(self, tenant_id: UUID, instance_id: UUID) -> WhatsappInstance | None: ...
    # Platform-scoped single-row lookup — used only on the super_admin path (cross-tenant role).
    async def get_by_id(self, instance_id: UUID) -> WhatsappInstance | None: ...
    # Uniqueness guards for the 1 outlet : 1 number rule (06 §3.5). Both columns are globally
    # unique, so these two lookups are deliberately unscoped: a duplicate must be reported as a
    # conflict rather than blow up on the DB constraint. get_by_phone_number is also the entry
    # point of the Tenant Resolver on inbound messages (E6-S3).
    async def get_by_outlet(self, outlet_id: UUID) -> WhatsappInstance | None: ...
    async def get_by_phone_number(self, phone_number: str) -> WhatsappInstance | None: ...
    # Resolver entry point for inbound webhooks: the instance id in the payload identifies the
    # instance whose per-instance secret must match. Unscoped by design (no tenant context yet).
    async def get_by_wuzapi_instance_id(
        self, wuzapi_instance_id: str
    ) -> WhatsappInstance | None: ...
    async def list(
        self, tenant_id: UUID, outlet_id: UUID | None, limit: int, offset: int
    ) -> tuple[list[WhatsappInstance], int]: ...
    # Platform-wide monitoring (E6-S5): instances not connected whose last successful connection
    # is older than the cutoff (or never connected). Cross-tenant by design — ops-facing.
    # Sequence, not list: `list` is shadowed by the paging method above inside this class body.
    async def list_disconnected_before(self, cutoff: datetime) -> Sequence[WhatsappInstance]: ...
    async def update(self, tenant_id: UUID, instance: WhatsappInstance) -> WhatsappInstance: ...
    async def delete(self, tenant_id: UUID, instance_id: UUID) -> None: ...


class ConversationRepository(Protocol):
    async def add(self, conversation: Conversation) -> Conversation: ...
    async def get(self, tenant_id: UUID, conversation_id: UUID) -> Conversation | None: ...
    # Find-or-create key of every inbound message; UNIQUE (outlet_id, customer_phone) (06 §3.10).
    async def get_by_outlet_and_phone(
        self, tenant_id: UUID, outlet_id: UUID, customer_phone: str
    ) -> Conversation | None: ...
    async def update(self, tenant_id: UUID, conversation: Conversation) -> Conversation: ...
    # Retention (PRD §12): threads idle since before `cutoff` and not yet anonymised. Unscoped
    # by tenant on purpose — this runs as a platform-wide job, not inside a request.
    async def list_for_anonymization(self, cutoff: datetime, limit: int) -> list[Conversation]: ...
    async def anonymize(self, conversation: Conversation) -> None:
        """Persist the anonymised thread and blank its message bodies in one unit."""
        ...

    # E4-S2 (07 §6): read-only browsing, newest thread first. `outlet_ids` narrows the page to
    # a BM's/OM's assignments; None means no narrowing, an empty set means nothing is visible.
    async def list(
        self,
        tenant_id: UUID,
        filters: ConversationFilters,
        limit: int,
        offset: int,
        *,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> tuple[list[Conversation], int]: ...


@dataclass(frozen=True)
class ConversationFilters:
    """Optional narrowing for GET /conversations (07 §6)."""

    outlet_id: UUID | None = None
    status: str | None = None
    # Matches the customer phone or name — never the message bodies (privacy, 15 §5).
    search: str | None = None


class MessageRepository(Protocol):
    async def add(self, message: Message) -> Message: ...
    # Webhook idempotency guard. wa_message_id is globally UNIQUE (06 §3.11), so this lookup is
    # deliberately unscoped — a duplicate must be caught regardless of tenant.
    async def exists_by_wa_message_id(self, wa_message_id: str) -> bool: ...
    # AI history window (E5-S2): the last `limit` messages of one conversation, oldest first.
    async def list_recent(
        self, tenant_id: UUID, conversation_id: UUID, limit: int
    ) -> Sequence[Message]: ...
    # E4-S2 (07 §6): paged history of one thread, oldest first — the order a human reads.
    async def list_for_conversation(
        self, tenant_id: UUID, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], int]: ...


class UserRepository(Protocol):
    async def add(self, user: User) -> User: ...
    # Deliberately unscoped: this is the lookup that *establishes* the tenant for a request
    # (its id comes from a signed JWT, never a URL), and a super_admin has no tenant to filter
    # by. Admin endpoints must use get_in_tenant() instead — see 11 §5.
    async def get(self, user_id: UUID) -> User | None: ...
    # Tenant-filtered read for user administration (E2-S4).
    async def get_in_tenant(self, tenant_id: UUID, user_id: UUID) -> User | None: ...
    async def get_by_email(self, email: str) -> User | None: ...
    async def list(self, tenant_id: UUID, limit: int, offset: int) -> tuple[list[User], int]: ...
    async def update(self, user: User) -> User: ...
    # Replace the whole assignment set for a user (E2-S4); an empty set clears it.
    async def set_brand_assignments(self, user_id: UUID, brand_ids: frozenset[UUID]) -> None: ...
    async def set_outlet_assignments(self, user_id: UUID, outlet_ids: frozenset[UUID]) -> None: ...
    async def touch_last_login(self, user_id: UUID, when: datetime) -> None: ...
    async def brand_ids_for(self, user_id: UUID) -> frozenset[UUID]: ...
    async def outlet_ids_for(self, user_id: UUID) -> frozenset[UUID]: ...


@dataclass(frozen=True)
class AnalyticsWindow:
    """Half-open range [starts_at, ends_at) — absolute instants, like every other timestamp."""

    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True)
class OutletAnalytics:
    """Per-outlet aggregate for E7-S6 (03 §10). Counts are exact; see the caveat below.

    ``unknown_replies`` is the only approximate figure: it is recovered by phrase-matching the
    reply text, because nothing in the schema records that the model declined to answer
    (see domain/services/answer_classification.py).
    """

    outlet_id: UUID
    conversations: int
    inbound_messages: int
    outbound_messages: int
    # Outbound rows with ai_model NULL — the pipeline never got an answer (E4-S3). Exact.
    fallback_replies: int
    # Approximate. Model answered, but declined to invent (12 §2.1 rule 2).
    unknown_replies: int
    ai_latency_ms_avg: int | None
    ai_latency_ms_p95: int | None


@dataclass(frozen=True)
class DailyAnalytics:
    """One row per day, in the outlet's own timezone — an operator reads days locally."""

    day: date
    inbound_messages: int
    outbound_messages: int
    fallback_replies: int
    unknown_replies: int


class AnalyticsRepository(Protocol):
    async def outlet_summary(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        *,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> list[OutletAnalytics]:
        """Aggregate per outlet. ``only_outlet_ids`` narrows to a BM/OM assignment; None means
        no narrowing, an empty set means nothing is visible (15 §2)."""
        ...

    async def daily_series(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        *,
        outlet_id: UUID | None = None,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> list[DailyAnalytics]: ...
