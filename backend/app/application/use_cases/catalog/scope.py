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
from app.domain.value_objects.role import Role


@dataclass(frozen=True)
class CatalogParent:
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None


def require_catalog_write(ctx: RequestContext, brand_id: UUID, outlet_id: UUID | None) -> None:
    """Gate a write against the row it targets (E3-S4, 15 §2).

    The answer depends on *which* row, not just on the role, so this runs after the target is
    known. Two levels:

    * **brand row** (``outlet_id is None``) — the shared definition every outlet inherits.
      SA/TA/BM may write it; an outlet manager may only read it, and expresses local deviation
      as an outlet row instead.
    * **outlet row** — SA/TA anywhere in the tenant, BM within their brands, OM within their
      own outlets.

    Being outside one's assignment raises ``EntityNotFound`` (404), not ``PermissionDenied``:
    the role is allowed the action in principle, so a 403 would only reveal that the row exists
    (07 §1). Being the wrong role for the *level* is a genuine 403 — it leaks nothing.
    """
    if outlet_id is None and not ctx.role.can_manage_brand_catalog():
        raise PermissionDenied("role cannot manage brand-level catalog entries")

    if ctx.role is Role.BRAND_MANAGER and brand_id not in ctx.brand_ids:
        raise EntityNotFound("catalog entry not found")
    if (
        ctx.role is Role.OUTLET_MANAGER
        and outlet_id is not None
        and outlet_id not in ctx.outlet_ids
    ):
        raise EntityNotFound("catalog entry not found")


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
