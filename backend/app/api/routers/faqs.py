"""FAQ CRUD endpoints (E3-S2, 07 §4)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import (
    get_brand_repo,
    get_clock,
    get_current_context,
    get_faq_repo,
    get_outlet_repo,
)
from app.api.schemas.common import ok, page_meta
from app.api.schemas.faq import FaqCreate, FaqRead, FaqUpdate
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    FaqFilters,
    FaqRepository,
    OutletRepository,
)
from app.application.use_cases.catalog.faqs import (
    CreateFaq,
    DeleteFaq,
    FaqChanges,
    GetFaq,
    ListFaqs,
    NewFaq,
    UpdateFaq,
)

router = APIRouter(prefix="/faqs", tags=["catalog"])


@router.post("", status_code=201)
async def create_faq(
    payload: FaqCreate,
    ctx: RequestContext = Depends(get_current_context),
    faqs: FaqRepository = Depends(get_faq_repo),
    brands: BrandRepository = Depends(get_brand_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    faq = await CreateFaq(faqs, brands, outlets, clock).execute(
        ctx,
        NewFaq(
            brand_id=payload.brand_id,
            outlet_id=payload.outlet_id,
            question=payload.question,
            answer=payload.answer,
            is_active=payload.is_active,
            sort_order=payload.sort_order,
        ),
    )
    return ok(FaqRead.model_validate(faq))


@router.get("")
async def list_faqs(
    ctx: RequestContext = Depends(get_current_context),
    faqs: FaqRepository = Depends(get_faq_repo),
    tenant_id: UUID | None = Query(default=None),
    brand_id: UUID | None = Query(default=None),
    outlet_id: UUID | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    filters = FaqFilters(brand_id=brand_id, outlet_id=outlet_id, is_active=is_active)
    items, total = await ListFaqs(faqs).execute(ctx, tenant_id, filters, page, per_page)
    return ok([FaqRead.model_validate(f) for f in items], page_meta(page, per_page, total))


@router.get("/{faq_id}")
async def get_faq(
    faq_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    faqs: FaqRepository = Depends(get_faq_repo),
) -> dict[str, Any]:
    faq = await GetFaq(faqs).execute(ctx, faq_id)
    return ok(FaqRead.model_validate(faq))


@router.patch("/{faq_id}")
async def update_faq(
    faq_id: UUID,
    payload: FaqUpdate,
    ctx: RequestContext = Depends(get_current_context),
    faqs: FaqRepository = Depends(get_faq_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    faq = await UpdateFaq(faqs, clock).execute(
        ctx,
        faq_id,
        FaqChanges(
            question=payload.question,
            answer=payload.answer,
            is_active=payload.is_active,
            sort_order=payload.sort_order,
        ),
    )
    return ok(FaqRead.model_validate(faq))


@router.delete("/{faq_id}", status_code=204)
async def delete_faq(
    faq_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    faqs: FaqRepository = Depends(get_faq_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeleteFaq(faqs, clock).execute(ctx, faq_id)
    return Response(status_code=204)
