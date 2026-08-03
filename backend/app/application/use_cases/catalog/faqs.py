"""FAQ CRUD use cases (E3-S2, 07 §4). Sorted by ``sort_order``; filterable by ``is_active``."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    FaqFilters,
    FaqRepository,
    OutletRepository,
)
from app.application.use_cases.catalog.scope import (
    require_catalog_write,
    resolve_catalog_parent,
    resolve_list_scope,
)
from app.domain.entities.faq import Faq
from app.domain.errors import EntityNotFound


@dataclass(frozen=True)
class NewFaq:
    brand_id: UUID
    question: str
    answer: str
    outlet_id: UUID | None = None
    is_active: bool = True
    sort_order: int = 0


@dataclass(frozen=True)
class FaqChanges:
    question: str | None = None
    answer: str | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class CreateFaq:
    def __init__(
        self,
        faqs: FaqRepository,
        brands: BrandRepository,
        outlets: OutletRepository,
        clock: Clock,
    ) -> None:
        self._faqs = faqs
        self._brands = brands
        self._outlets = outlets
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewFaq) -> Faq:
        parent = await resolve_catalog_parent(
            self._brands, self._outlets, ctx, data.brand_id, data.outlet_id
        )
        require_catalog_write(ctx, parent.brand_id, parent.outlet_id)
        now = self._clock.now()
        faq = Faq(
            id=uuid4(),
            tenant_id=parent.tenant_id,
            brand_id=parent.brand_id,
            outlet_id=parent.outlet_id,
            question=data.question,
            answer=data.answer,
            is_active=data.is_active,
            sort_order=data.sort_order,
            created_at=now,
            updated_at=now,
        )
        return await self._faqs.add(faq)


class ListFaqs:
    def __init__(self, faqs: FaqRepository) -> None:
        self._faqs = faqs

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        filters: FaqFilters,
        page: int,
        per_page: int,
    ) -> tuple[list[Faq], int]:
        scope = resolve_list_scope(ctx, tenant_id)
        return await self._faqs.list(scope, filters, limit=per_page, offset=(page - 1) * per_page)


class GetFaq:
    def __init__(self, faqs: FaqRepository) -> None:
        self._faqs = faqs

    async def execute(self, ctx: RequestContext, faq_id: UUID) -> Faq:
        return await _load_scoped(self._faqs, ctx, faq_id)


class UpdateFaq:
    def __init__(self, faqs: FaqRepository, clock: Clock) -> None:
        self._faqs = faqs
        self._clock = clock

    async def execute(self, ctx: RequestContext, faq_id: UUID, changes: FaqChanges) -> Faq:
        faq = await _load_scoped(self._faqs, ctx, faq_id)
        require_catalog_write(ctx, faq.brand_id, faq.outlet_id)
        if changes.question is not None:
            faq.question = changes.question
        if changes.answer is not None:
            faq.answer = changes.answer
        if changes.is_active is not None:
            faq.is_active = changes.is_active
        if changes.sort_order is not None:
            faq.sort_order = changes.sort_order
        faq.updated_at = self._clock.now()
        return await self._faqs.update(faq.tenant_id, faq)


class DeleteFaq:
    def __init__(self, faqs: FaqRepository, clock: Clock) -> None:
        self._faqs = faqs
        self._clock = clock

    async def execute(self, ctx: RequestContext, faq_id: UUID) -> None:
        faq = await _load_scoped(self._faqs, ctx, faq_id)
        require_catalog_write(ctx, faq.brand_id, faq.outlet_id)
        now = self._clock.now()
        faq.deleted_at = now
        faq.updated_at = now
        await self._faqs.update(faq.tenant_id, faq)


async def _load_scoped(faqs: FaqRepository, ctx: RequestContext, faq_id: UUID) -> Faq:
    faq = (
        await faqs.get_by_id(faq_id)
        if ctx.is_super_admin
        else await faqs.get(ctx.require_tenant_id(), faq_id)
    )
    if faq is None:
        raise EntityNotFound("faq not found")
    return faq
