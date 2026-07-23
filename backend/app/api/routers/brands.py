"""Brand CRUD endpoints (07 §4). SA/TA manage; slug unique per tenant."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_brand_repo, get_clock, get_current_context, get_tenant_repo
from app.api.schemas.brand import BrandCreate, BrandRead, BrandUpdate
from app.api.schemas.common import ok, page_meta
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import BrandRepository, TenantRepository
from app.application.use_cases.organization.brands import (
    BrandChanges,
    CreateBrand,
    DeleteBrand,
    GetBrand,
    ListBrands,
    NewBrand,
    UpdateBrand,
)

router = APIRouter(prefix="/brands", tags=["brands"])


@router.post("", status_code=201)
async def create_brand(
    payload: BrandCreate,
    ctx: RequestContext = Depends(get_current_context),
    brands: BrandRepository = Depends(get_brand_repo),
    tenants: TenantRepository = Depends(get_tenant_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    brand = await CreateBrand(brands, tenants, clock).execute(
        ctx,
        NewBrand(
            tenant_id=payload.tenant_id,
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            logo_url=payload.logo_url,
        ),
    )
    return ok(BrandRead.model_validate(brand))


@router.get("")
async def list_brands(
    ctx: RequestContext = Depends(get_current_context),
    brands: BrandRepository = Depends(get_brand_repo),
    tenant_id: UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    items, total = await ListBrands(brands).execute(ctx, tenant_id, page, per_page)
    return ok([BrandRead.model_validate(b) for b in items], page_meta(page, per_page, total))


@router.get("/{brand_id}")
async def get_brand(
    brand_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    brands: BrandRepository = Depends(get_brand_repo),
) -> dict[str, Any]:
    brand = await GetBrand(brands).execute(ctx, brand_id)
    return ok(BrandRead.model_validate(brand))


@router.patch("/{brand_id}")
async def update_brand(
    brand_id: UUID,
    payload: BrandUpdate,
    ctx: RequestContext = Depends(get_current_context),
    brands: BrandRepository = Depends(get_brand_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    brand = await UpdateBrand(brands, clock).execute(
        ctx,
        brand_id,
        BrandChanges(
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            logo_url=payload.logo_url,
            status=payload.status,
        ),
    )
    return ok(BrandRead.model_validate(brand))


@router.delete("/{brand_id}", status_code=204)
async def delete_brand(
    brand_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    brands: BrandRepository = Depends(get_brand_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeleteBrand(brands, clock).execute(ctx, brand_id)
    return Response(status_code=204)
