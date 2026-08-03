"""Promotion CRUD use cases (E3-S3, 07 §4). Window validated; ``?active=`` uses the Clock."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    OutletRepository,
    PromotionFilters,
    PromotionRepository,
)
from app.application.use_cases.catalog.scope import (
    require_catalog_write,
    resolve_catalog_parent,
    resolve_list_scope,
)
from app.domain.entities.promotion import Promotion
from app.domain.errors import DomainValidationError, EntityNotFound


@dataclass(frozen=True)
class NewPromotion:
    brand_id: UUID
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None = None
    outlet_id: UUID | None = None
    is_active: bool = True
    terms: str | None = None


@dataclass(frozen=True)
class PromotionChanges:
    title: str | None = None
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool | None = None
    terms: str | None = None


def _validate_window(starts_at: datetime, ends_at: datetime | None) -> None:
    """Both bounds must be timezone-aware and ordered (07 §4).

    A naive datetime would be stored as if it were UTC, silently shifting a Jakarta promo by
    seven hours — rejected rather than guessed.
    """
    for label, value in (("starts_at", starts_at), ("ends_at", ends_at)):
        if value is not None and value.tzinfo is None:
            raise DomainValidationError(f"{label} must include a timezone offset")
    if ends_at is not None and starts_at >= ends_at:
        raise DomainValidationError("starts_at must be before ends_at")


class CreatePromotion:
    def __init__(
        self,
        promotions: PromotionRepository,
        brands: BrandRepository,
        outlets: OutletRepository,
        clock: Clock,
    ) -> None:
        self._promotions = promotions
        self._brands = brands
        self._outlets = outlets
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewPromotion) -> Promotion:
        parent = await resolve_catalog_parent(
            self._brands, self._outlets, ctx, data.brand_id, data.outlet_id
        )
        require_catalog_write(ctx, parent.brand_id, parent.outlet_id)
        _validate_window(data.starts_at, data.ends_at)
        now = self._clock.now()
        promotion = Promotion(
            id=uuid4(),
            tenant_id=parent.tenant_id,
            brand_id=parent.brand_id,
            outlet_id=parent.outlet_id,
            title=data.title,
            description=data.description,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            is_active=data.is_active,
            terms=data.terms,
            created_at=now,
            updated_at=now,
        )
        return await self._promotions.add(promotion)


class ListPromotions:
    def __init__(self, promotions: PromotionRepository, clock: Clock) -> None:
        self._promotions = promotions
        self._clock = clock

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        filters: PromotionFilters,
        page: int,
        per_page: int,
    ) -> tuple[list[Promotion], int]:
        scope = resolve_list_scope(ctx, tenant_id)
        if filters.active is not None:
            filters = dataclasses.replace(filters, running_at=self._clock.now())
        return await self._promotions.list(
            scope, filters, limit=per_page, offset=(page - 1) * per_page
        )


class GetPromotion:
    def __init__(self, promotions: PromotionRepository) -> None:
        self._promotions = promotions

    async def execute(self, ctx: RequestContext, promotion_id: UUID) -> Promotion:
        return await _load_scoped(self._promotions, ctx, promotion_id)


class UpdatePromotion:
    def __init__(self, promotions: PromotionRepository, clock: Clock) -> None:
        self._promotions = promotions
        self._clock = clock

    async def execute(
        self, ctx: RequestContext, promotion_id: UUID, changes: PromotionChanges
    ) -> Promotion:
        promotion = await _load_scoped(self._promotions, ctx, promotion_id)
        require_catalog_write(ctx, promotion.brand_id, promotion.outlet_id)
        starts_at = changes.starts_at if changes.starts_at is not None else promotion.starts_at
        ends_at = changes.ends_at if changes.ends_at is not None else promotion.ends_at
        _validate_window(starts_at, ends_at)
        promotion.starts_at = starts_at
        promotion.ends_at = ends_at
        if changes.title is not None:
            promotion.title = changes.title
        if changes.description is not None:
            promotion.description = changes.description
        if changes.is_active is not None:
            promotion.is_active = changes.is_active
        if changes.terms is not None:
            promotion.terms = changes.terms
        promotion.updated_at = self._clock.now()
        return await self._promotions.update(promotion.tenant_id, promotion)


class DeletePromotion:
    def __init__(self, promotions: PromotionRepository, clock: Clock) -> None:
        self._promotions = promotions
        self._clock = clock

    async def execute(self, ctx: RequestContext, promotion_id: UUID) -> None:
        promotion = await _load_scoped(self._promotions, ctx, promotion_id)
        require_catalog_write(ctx, promotion.brand_id, promotion.outlet_id)
        now = self._clock.now()
        promotion.deleted_at = now
        promotion.updated_at = now
        await self._promotions.update(promotion.tenant_id, promotion)


async def _load_scoped(
    promotions: PromotionRepository, ctx: RequestContext, promotion_id: UUID
) -> Promotion:
    promotion = (
        await promotions.get_by_id(promotion_id)
        if ctx.is_super_admin
        else await promotions.get(ctx.require_tenant_id(), promotion_id)
    )
    if promotion is None:
        raise EntityNotFound("promotion not found")
    return promotion
