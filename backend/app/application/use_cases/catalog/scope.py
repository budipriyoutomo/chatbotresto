"""Scope resolution shared by the menu/FAQ/promotion use cases (14 §3, 15 §3).

Two stages, in this order: permission (403 if the role may not act at all), then scope (404 if
the parent lies outside the caller's tenant — never 403, so another tenant's data cannot leak).
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.context import RequestContext
from app.application.ports.repositories import BrandRepository, OutletRepository
from app.domain.errors import DomainValidationError, EntityNotFound, PermissionDenied


@dataclass(frozen=True)
class CatalogParent:
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None


def require_catalog_writer(ctx: RequestContext) -> None:
    if not ctx.role.can_manage_catalog():
        raise PermissionDenied("role cannot manage catalog entries")


async def resolve_catalog_parent(
    brands: BrandRepository,
    outlets: OutletRepository,
    ctx: RequestContext,
    brand_id: UUID,
    outlet_id: UUID | None,
) -> CatalogParent:
    """Validate the brand (and optional outlet) a catalog row is being attached to.

    ``tenant_id`` is derived from the brand, never taken from the request body. An outlet that
    belongs to a different brand is a malformed row (400), not a scope violation.
    """
    brand = (
        await brands.get_by_id(brand_id)
        if ctx.is_super_admin
        else await brands.get(ctx.require_tenant_id(), brand_id)
    )
    if brand is None:
        raise EntityNotFound("brand not found")
    if outlet_id is None:
        return CatalogParent(tenant_id=brand.tenant_id, brand_id=brand.id, outlet_id=None)

    outlet = (
        await outlets.get_by_id(outlet_id)
        if ctx.is_super_admin
        else await outlets.get(ctx.require_tenant_id(), outlet_id)
    )
    if outlet is None:
        raise EntityNotFound("outlet not found")
    if outlet.brand_id != brand.id:
        raise DomainValidationError("outlet does not belong to the given brand")
    return CatalogParent(tenant_id=brand.tenant_id, brand_id=brand.id, outlet_id=outlet.id)


def resolve_list_scope(ctx: RequestContext, tenant_id: UUID | None) -> UUID:
    """The tenant a list query runs in: explicit for SA (cross-tenant), from the token otherwise."""
    if not ctx.is_super_admin:
        return ctx.require_tenant_id()
    if tenant_id is None:
        raise DomainValidationError("super_admin must specify tenant_id to list catalog entries")
    return tenant_id
