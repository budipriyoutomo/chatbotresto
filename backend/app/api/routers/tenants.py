"""Tenant CRUD endpoints (07 §4). SA manages; TA reads/limited-updates its own."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_clock, get_current_context, get_tenant_repo
from app.api.schemas.common import ok, page_meta
from app.api.schemas.tenant import TenantCreate, TenantRead, TenantUpdate
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import TenantRepository
from app.application.use_cases.organization.tenants import (
    CreateTenant,
    DeleteTenant,
    GetTenant,
    ListTenants,
    NewTenant,
    TenantChanges,
    UpdateTenant,
)

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.post("", status_code=201)
async def create_tenant(
    payload: TenantCreate,
    ctx: RequestContext = Depends(get_current_context),
    tenants: TenantRepository = Depends(get_tenant_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    tenant = await CreateTenant(tenants, clock).execute(
        ctx, NewTenant(name=payload.name, slug=payload.slug, settings=payload.settings)
    )
    return ok(TenantRead.model_validate(tenant))


@router.get("")
async def list_tenants(
    ctx: RequestContext = Depends(get_current_context),
    tenants: TenantRepository = Depends(get_tenant_repo),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    items, total = await ListTenants(tenants).execute(ctx, page, per_page)
    return ok([TenantRead.model_validate(t) for t in items], page_meta(page, per_page, total))


@router.get("/{tenant_id}")
async def get_tenant(
    tenant_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    tenants: TenantRepository = Depends(get_tenant_repo),
) -> dict[str, Any]:
    tenant = await GetTenant(tenants).execute(ctx, tenant_id)
    return ok(TenantRead.model_validate(tenant))


@router.patch("/{tenant_id}")
async def update_tenant(
    tenant_id: UUID,
    payload: TenantUpdate,
    ctx: RequestContext = Depends(get_current_context),
    tenants: TenantRepository = Depends(get_tenant_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    tenant = await UpdateTenant(tenants, clock).execute(
        ctx,
        tenant_id,
        TenantChanges(name=payload.name, status=payload.status, settings=payload.settings),
    )
    return ok(TenantRead.model_validate(tenant))


@router.delete("/{tenant_id}", status_code=204)
async def delete_tenant(
    tenant_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    tenants: TenantRepository = Depends(get_tenant_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeleteTenant(tenants, clock).execute(ctx, tenant_id)
    return Response(status_code=204)
