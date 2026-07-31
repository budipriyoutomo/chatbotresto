"""Promotion CRUD endpoints (E3-S3, 07 §4). ``?active=true`` = running right now."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import (
    get_brand_repo,
    get_clock,
    get_current_context,
    get_outlet_repo,
    get_promotion_repo,
)
from app.api.schemas.common import ok, page_meta
from app.api.schemas.promotion import PromotionCreate, PromotionRead, PromotionUpdate
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    OutletRepository,
    PromotionFilters,
    PromotionRepository,
)
from app.application.use_cases.catalog.promotions import (
    CreatePromotion,
    DeletePromotion,
    GetPromotion,
    ListPromotions,
    NewPromotion,
    PromotionChanges,
    UpdatePromotion,
)

router = APIRouter(prefix="/promotions", tags=["catalog"])


@router.post("", status_code=201)
async def create_promotion(
    payload: PromotionCreate,
    ctx: RequestContext = Depends(get_current_context),
    promotions: PromotionRepository = Depends(get_promotion_repo),
    brands: BrandRepository = Depends(get_brand_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    promotion = await CreatePromotion(promotions, brands, outlets, clock).execute(
        ctx,
        NewPromotion(
            brand_id=payload.brand_id,
            outlet_id=payload.outlet_id,
            title=payload.title,
            description=payload.description,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            is_active=payload.is_active,
            terms=payload.terms,
        ),
    )
    return ok(PromotionRead.model_validate(promotion))


@router.get("")
async def list_promotions(
    ctx: RequestContext = Depends(get_current_context),
    promotions: PromotionRepository = Depends(get_promotion_repo),
    clock: Clock = Depends(get_clock),
    tenant_id: UUID | None = Query(default=None),
    brand_id: UUID | None = Query(default=None),
    outlet_id: UUID | None = Query(default=None),
    active: bool | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    filters = PromotionFilters(brand_id=brand_id, outlet_id=outlet_id, active=active)
    items, total = await ListPromotions(promotions, clock).execute(
        ctx, tenant_id, filters, page, per_page
    )
    return ok([PromotionRead.model_validate(p) for p in items], page_meta(page, per_page, total))


@router.get("/{promotion_id}")
async def get_promotion(
    promotion_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    promotions: PromotionRepository = Depends(get_promotion_repo),
) -> dict[str, Any]:
    promotion = await GetPromotion(promotions).execute(ctx, promotion_id)
    return ok(PromotionRead.model_validate(promotion))


@router.patch("/{promotion_id}")
async def update_promotion(
    promotion_id: UUID,
    payload: PromotionUpdate,
    ctx: RequestContext = Depends(get_current_context),
    promotions: PromotionRepository = Depends(get_promotion_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    promotion = await UpdatePromotion(promotions, clock).execute(
        ctx,
        promotion_id,
        PromotionChanges(
            title=payload.title,
            description=payload.description,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            is_active=payload.is_active,
            terms=payload.terms,
        ),
    )
    return ok(PromotionRead.model_validate(promotion))


@router.delete("/{promotion_id}", status_code=204)
async def delete_promotion(
    promotion_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    promotions: PromotionRepository = Depends(get_promotion_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeletePromotion(promotions, clock).execute(ctx, promotion_id)
    return Response(status_code=204)
