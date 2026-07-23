"""Outlet CRUD endpoints (07 §4). Tenant derived from the parent brand; hours/tz validated."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_brand_repo, get_clock, get_current_context, get_outlet_repo
from app.api.schemas.common import ok, page_meta
from app.api.schemas.outlet import OutletCreate, OutletRead, OutletUpdate
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import BrandRepository, OutletRepository
from app.application.use_cases.organization.outlets import (
    CreateOutlet,
    DeleteOutlet,
    GetOutlet,
    ListOutlets,
    NewOutlet,
    OutletChanges,
    UpdateOutlet,
)

router = APIRouter(prefix="/outlets", tags=["outlets"])


@router.post("", status_code=201)
async def create_outlet(
    payload: OutletCreate,
    ctx: RequestContext = Depends(get_current_context),
    outlets: OutletRepository = Depends(get_outlet_repo),
    brands: BrandRepository = Depends(get_brand_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    outlet = await CreateOutlet(outlets, brands, clock).execute(
        ctx,
        NewOutlet(
            brand_id=payload.brand_id,
            name=payload.name,
            slug=payload.slug,
            address=payload.address,
            city=payload.city,
            phone=payload.phone,
            latitude=payload.latitude,
            longitude=payload.longitude,
            opening_hours=payload.opening_hours,
            timezone=payload.timezone,
        ),
    )
    return ok(OutletRead.model_validate(outlet))


@router.get("")
async def list_outlets(
    ctx: RequestContext = Depends(get_current_context),
    outlets: OutletRepository = Depends(get_outlet_repo),
    tenant_id: UUID | None = Query(default=None),
    brand_id: UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    items, total = await ListOutlets(outlets).execute(ctx, tenant_id, brand_id, page, per_page)
    return ok([OutletRead.model_validate(o) for o in items], page_meta(page, per_page, total))


@router.get("/{outlet_id}")
async def get_outlet(
    outlet_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    outlets: OutletRepository = Depends(get_outlet_repo),
) -> dict[str, Any]:
    outlet = await GetOutlet(outlets).execute(ctx, outlet_id)
    return ok(OutletRead.model_validate(outlet))


@router.patch("/{outlet_id}")
async def update_outlet(
    outlet_id: UUID,
    payload: OutletUpdate,
    ctx: RequestContext = Depends(get_current_context),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    outlet = await UpdateOutlet(outlets, clock).execute(
        ctx,
        outlet_id,
        OutletChanges(
            name=payload.name,
            slug=payload.slug,
            address=payload.address,
            city=payload.city,
            phone=payload.phone,
            opening_hours=payload.opening_hours,
            timezone=payload.timezone,
            status=payload.status,
        ),
    )
    return ok(OutletRead.model_validate(outlet))


@router.delete("/{outlet_id}", status_code=204)
async def delete_outlet(
    outlet_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeleteOutlet(outlets, clock).execute(ctx, outlet_id)
    return Response(status_code=204)
