"""Brand CRUD use cases (E2-S2). SA/TA manage; slug unique per tenant; scope → 404."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import BrandRepository, TenantRepository
from app.domain.entities.brand import Brand
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
    ScopeViolation,
)
from app.domain.value_objects.role import Role
from app.domain.value_objects.slug import validate_slug

BRAND_STATUSES = frozenset({"active", "suspended"})


@dataclass(frozen=True)
class NewBrand:
    tenant_id: UUID
    name: str
    slug: str
    description: str | None = None
    logo_url: str | None = None


@dataclass(frozen=True)
class BrandChanges:
    name: str | None = None
    slug: str | None = None
    description: str | None = None
    logo_url: str | None = None
    status: str | None = None


def _resolve_write_tenant(ctx: RequestContext, requested: UUID) -> UUID:
    """SA may target any tenant; anyone else is pinned to their own (mismatch → 404)."""
    if ctx.is_super_admin:
        return requested
    if requested != ctx.tenant_id:
        raise ScopeViolation("tenant out of scope")
    return ctx.require_tenant_id()


class CreateBrand:
    def __init__(self, brands: BrandRepository, tenants: TenantRepository, clock: Clock) -> None:
        self._brands = brands
        self._tenants = tenants
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewBrand) -> Brand:
        if not ctx.role.can_manage_organization():
            raise PermissionDenied("role cannot create brands")
        tenant_id = _resolve_write_tenant(ctx, data.tenant_id)
        if await self._tenants.get(tenant_id) is None:
            raise EntityNotFound("tenant not found")
        validate_slug(data.slug)
        if await self._brands.get_by_slug(tenant_id, data.slug) is not None:
            raise ResourceConflict(f"brand slug already exists in tenant: {data.slug}")
        now = self._clock.now()
        brand = Brand(
            id=uuid4(),
            tenant_id=tenant_id,
            name=data.name,
            slug=data.slug,
            description=data.description,
            logo_url=data.logo_url,
            created_at=now,
            updated_at=now,
        )
        return await self._brands.add(brand)


class ListBrands:
    def __init__(self, brands: BrandRepository) -> None:
        self._brands = brands

    async def execute(
        self, ctx: RequestContext, tenant_id: UUID | None, page: int, per_page: int
    ) -> tuple[list[Brand], int]:
        _require_brand_reader(ctx)
        scope = _resolve_list_tenant(ctx, tenant_id)
        return await self._brands.list(
            scope,
            limit=per_page,
            offset=(page - 1) * per_page,
            only_ids=_visible_brand_ids(ctx),
        )


class GetBrand:
    def __init__(self, brands: BrandRepository) -> None:
        self._brands = brands

    async def execute(self, ctx: RequestContext, brand_id: UUID) -> Brand:
        _require_brand_reader(ctx)
        return await _load_scoped_brand(self._brands, ctx, brand_id)


class UpdateBrand:
    def __init__(self, brands: BrandRepository, clock: Clock) -> None:
        self._brands = brands
        self._clock = clock

    async def execute(self, ctx: RequestContext, brand_id: UUID, changes: BrandChanges) -> Brand:
        if not ctx.role.can_manage_organization():
            raise PermissionDenied("role cannot update brands")
        brand = await _load_scoped_brand(self._brands, ctx, brand_id)
        if changes.slug is not None and changes.slug != brand.slug:
            validate_slug(changes.slug)
            if await self._brands.get_by_slug(brand.tenant_id, changes.slug) is not None:
                raise ResourceConflict(f"brand slug already exists: {changes.slug}")
            brand.slug = changes.slug
        if changes.name is not None:
            brand.name = changes.name
        if changes.description is not None:
            brand.description = changes.description
        if changes.logo_url is not None:
            brand.logo_url = changes.logo_url
        if changes.status is not None:
            if changes.status not in BRAND_STATUSES:
                raise DomainValidationError(f"invalid brand status: {changes.status}")
            brand.status = changes.status
        brand.updated_at = self._clock.now()
        return await self._brands.update(brand.tenant_id, brand)


class DeleteBrand:
    def __init__(self, brands: BrandRepository, clock: Clock) -> None:
        self._brands = brands
        self._clock = clock

    async def execute(self, ctx: RequestContext, brand_id: UUID) -> None:
        if not ctx.role.can_manage_organization():
            raise PermissionDenied("role cannot delete brands")
        brand = await _load_scoped_brand(self._brands, ctx, brand_id)
        now = self._clock.now()
        brand.deleted_at = now
        brand.updated_at = now
        await self._brands.update(brand.tenant_id, brand)


def _resolve_list_tenant(ctx: RequestContext, requested: UUID | None) -> UUID:
    if ctx.is_super_admin:
        if requested is None:
            raise DomainValidationError("super_admin must specify tenant_id to list brands")
        return requested
    return ctx.require_tenant_id()


def _require_brand_reader(ctx: RequestContext) -> None:
    """15 §2: an outlet_manager works below brand level and has no brand access at all.

    A flat 403 here leaks nothing — it is a statement about the role, not about which brands
    happen to exist.
    """
    if not ctx.role.can_read_brands():
        raise PermissionDenied("role cannot read brands")


def _visible_brand_ids(ctx: RequestContext) -> frozenset[UUID] | None:
    """None = every brand in the tenant; a set = only these (E2-S5, 15 §2 "R*")."""
    return ctx.brand_ids if ctx.role is Role.BRAND_MANAGER else None


async def _load_scoped_brand(brands: BrandRepository, ctx: RequestContext, brand_id: UUID) -> Brand:
    if ctx.is_super_admin:
        brand = await brands.get_by_id(brand_id)
    else:
        brand = await brands.get(ctx.require_tenant_id(), brand_id)
    if brand is None:
        # Missing or out-of-scope both surface as 404 so tenant existence never leaks.
        raise EntityNotFound("brand not found")
    if ctx.role is Role.BRAND_MANAGER and brand.id not in ctx.brand_ids:
        # Inside the tenant but outside the assignment: still 404, never 403 (07 §1).
        raise EntityNotFound("brand not found")
    return brand
