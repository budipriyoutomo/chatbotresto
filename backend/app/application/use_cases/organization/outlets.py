"""Outlet CRUD use cases (E2-S3). Tenant derived from the parent brand; hours/tz validated."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import BrandRepository, OutletRepository
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
)
from app.domain.value_objects.opening_hours import OpeningHours
from app.domain.value_objects.role import Role
from app.domain.value_objects.slug import validate_slug
from app.domain.value_objects.timezone import validate_timezone

OUTLET_STATUSES = frozenset({"active", "suspended"})


@dataclass(frozen=True)
class NewOutlet:
    brand_id: UUID
    name: str
    slug: str
    address: str | None = None
    city: str | None = None
    phone: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    opening_hours: dict[str, Any] = field(default_factory=dict)
    timezone: str = "Asia/Jakarta"


@dataclass(frozen=True)
class OutletChanges:
    name: str | None = None
    slug: str | None = None
    address: str | None = None
    city: str | None = None
    phone: str | None = None
    opening_hours: dict[str, Any] | None = None
    timezone: str | None = None
    status: str | None = None


class CreateOutlet:
    def __init__(self, outlets: OutletRepository, brands: BrandRepository, clock: Clock) -> None:
        self._outlets = outlets
        self._brands = brands
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewOutlet) -> Outlet:
        if not ctx.role.can_manage_organization():
            raise PermissionDenied("role cannot create outlets")
        brand = await _load_scoped_brand_for_write(self._brands, ctx, data.brand_id)
        validate_slug(data.slug)
        validate_timezone(data.timezone)
        hours = OpeningHours.from_dict(data.opening_hours).to_dict()
        if await self._outlets.get_by_slug(brand.tenant_id, brand.id, data.slug) is not None:
            raise ResourceConflict(f"outlet slug already exists in brand: {data.slug}")
        now = self._clock.now()
        outlet = Outlet(
            id=uuid4(),
            tenant_id=brand.tenant_id,
            brand_id=brand.id,
            name=data.name,
            slug=data.slug,
            address=data.address,
            city=data.city,
            phone=data.phone,
            latitude=data.latitude,
            longitude=data.longitude,
            opening_hours=hours,
            timezone=data.timezone,
            created_at=now,
            updated_at=now,
        )
        return await self._outlets.add(outlet)


class ListOutlets:
    def __init__(self, outlets: OutletRepository) -> None:
        self._outlets = outlets

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        brand_id: UUID | None,
        page: int,
        per_page: int,
    ) -> tuple[list[Outlet], int]:
        if ctx.is_super_admin:
            if tenant_id is None:
                raise DomainValidationError("super_admin must specify tenant_id to list outlets")
            scope = tenant_id
        else:
            scope = ctx.require_tenant_id()
        return await self._outlets.list(
            scope,
            brand_id,
            limit=per_page,
            offset=(page - 1) * per_page,
            only_brand_ids=ctx.brand_ids if ctx.role is Role.BRAND_MANAGER else None,
            only_ids=ctx.outlet_ids if ctx.role is Role.OUTLET_MANAGER else None,
        )


class GetOutlet:
    def __init__(self, outlets: OutletRepository) -> None:
        self._outlets = outlets

    async def execute(self, ctx: RequestContext, outlet_id: UUID) -> Outlet:
        return await _load_scoped_outlet(self._outlets, ctx, outlet_id)


class UpdateOutlet:
    def __init__(self, outlets: OutletRepository, clock: Clock) -> None:
        self._outlets = outlets
        self._clock = clock

    async def execute(self, ctx: RequestContext, outlet_id: UUID, changes: OutletChanges) -> Outlet:
        _require_outlet_update(ctx, changes)
        outlet = await _load_scoped_outlet(self._outlets, ctx, outlet_id)
        if changes.slug is not None and changes.slug != outlet.slug:
            validate_slug(changes.slug)
            clash = await self._outlets.get_by_slug(outlet.tenant_id, outlet.brand_id, changes.slug)
            if clash is not None:
                raise ResourceConflict(f"outlet slug already exists: {changes.slug}")
            outlet.slug = changes.slug
        if changes.timezone is not None:
            validate_timezone(changes.timezone)
            outlet.timezone = changes.timezone
        if changes.opening_hours is not None:
            outlet.opening_hours = OpeningHours.from_dict(changes.opening_hours).to_dict()
        if changes.name is not None:
            outlet.name = changes.name
        if changes.address is not None:
            outlet.address = changes.address
        if changes.city is not None:
            outlet.city = changes.city
        if changes.phone is not None:
            outlet.phone = changes.phone
        if changes.status is not None:
            if changes.status not in OUTLET_STATUSES:
                raise DomainValidationError(f"invalid outlet status: {changes.status}")
            outlet.status = changes.status
        outlet.updated_at = self._clock.now()
        return await self._outlets.update(outlet.tenant_id, outlet)


class DeleteOutlet:
    def __init__(self, outlets: OutletRepository, clock: Clock) -> None:
        self._outlets = outlets
        self._clock = clock

    async def execute(self, ctx: RequestContext, outlet_id: UUID) -> None:
        if not ctx.role.can_manage_organization():
            raise PermissionDenied("role cannot delete outlets")
        outlet = await _load_scoped_outlet(self._outlets, ctx, outlet_id)
        now = self._clock.now()
        outlet.deleted_at = now
        outlet.updated_at = now
        await self._outlets.update(outlet.tenant_id, outlet)


async def _load_scoped_brand_for_write(
    brands: BrandRepository, ctx: RequestContext, brand_id: UUID
) -> Brand:
    if ctx.is_super_admin:
        brand = await brands.get_by_id(brand_id)
    else:
        brand = await brands.get(ctx.require_tenant_id(), brand_id)
    if brand is None:
        raise EntityNotFound("brand not found")
    return brand


# 15 §2: an outlet_manager may keep their own outlet's day-to-day details current, and
# nothing else. Renaming, re-slugging, or suspending an outlet stays with SA/TA.
OUTLET_MANAGER_EDITABLE_FIELDS = frozenset({"opening_hours", "phone"})


def _require_outlet_update(ctx: RequestContext, changes: OutletChanges) -> None:
    if ctx.role.can_manage_organization():
        return
    if ctx.role is not Role.OUTLET_MANAGER:
        raise PermissionDenied("role cannot update outlets")
    requested = {name for name, value in vars(changes).items() if value is not None}
    forbidden = requested - OUTLET_MANAGER_EDITABLE_FIELDS
    if forbidden:
        # A 403 about *fields*, not about the row: it reveals the rule, not the data.
        raise PermissionDenied(f"outlet_manager cannot change: {', '.join(sorted(forbidden))}")


async def _load_scoped_outlet(
    outlets: OutletRepository, ctx: RequestContext, outlet_id: UUID
) -> Outlet:
    if ctx.is_super_admin:
        outlet = await outlets.get_by_id(outlet_id)
    else:
        outlet = await outlets.get(ctx.require_tenant_id(), outlet_id)
    if outlet is None:
        raise EntityNotFound("outlet not found")
    # Inside the tenant but outside the assignment is still 404, never 403 (07 §1).
    if ctx.role is Role.BRAND_MANAGER and outlet.brand_id not in ctx.brand_ids:
        raise EntityNotFound("outlet not found")
    if ctx.role is Role.OUTLET_MANAGER and outlet.id not in ctx.outlet_ids:
        raise EntityNotFound("outlet not found")
    return outlet
