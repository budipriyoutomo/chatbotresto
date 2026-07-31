"""Menu CRUD endpoints (E3-S1, 07 §4). Tenant derived from the parent brand, never the body."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import (
    get_brand_repo,
    get_clock,
    get_current_context,
    get_menu_repo,
    get_outlet_repo,
)
from app.api.schemas.common import ok, page_meta
from app.api.schemas.menu import MenuItemCreate, MenuItemRead, MenuItemUpdate
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    MenuFilters,
    MenuRepository,
    OutletRepository,
)
from app.application.use_cases.catalog.menus import (
    CreateMenuItem,
    DeleteMenuItem,
    GetMenuItem,
    ListMenuItems,
    MenuItemChanges,
    NewMenuItem,
    UpdateMenuItem,
)

router = APIRouter(prefix="/menus", tags=["catalog"])


@router.post("", status_code=201)
async def create_menu_item(
    payload: MenuItemCreate,
    ctx: RequestContext = Depends(get_current_context),
    menus: MenuRepository = Depends(get_menu_repo),
    brands: BrandRepository = Depends(get_brand_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    item = await CreateMenuItem(menus, brands, outlets, clock).execute(
        ctx,
        NewMenuItem(
            brand_id=payload.brand_id,
            outlet_id=payload.outlet_id,
            name=payload.name,
            price=payload.price,
            currency=payload.currency,
            category=payload.category,
            description=payload.description,
            is_available=payload.is_available,
            image_url=payload.image_url,
        ),
    )
    return ok(MenuItemRead.from_entity(item))


@router.get("")
async def list_menu_items(
    ctx: RequestContext = Depends(get_current_context),
    menus: MenuRepository = Depends(get_menu_repo),
    tenant_id: UUID | None = Query(default=None),
    brand_id: UUID | None = Query(default=None),
    outlet_id: UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    is_available: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    filters = MenuFilters(
        brand_id=brand_id,
        outlet_id=outlet_id,
        category=category,
        is_available=is_available,
        search=q,
    )
    items, total = await ListMenuItems(menus).execute(ctx, tenant_id, filters, page, per_page)
    return ok([MenuItemRead.from_entity(i) for i in items], page_meta(page, per_page, total))


@router.get("/{menu_id}")
async def get_menu_item(
    menu_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    menus: MenuRepository = Depends(get_menu_repo),
) -> dict[str, Any]:
    item = await GetMenuItem(menus).execute(ctx, menu_id)
    return ok(MenuItemRead.from_entity(item))


@router.patch("/{menu_id}")
async def update_menu_item(
    menu_id: UUID,
    payload: MenuItemUpdate,
    ctx: RequestContext = Depends(get_current_context),
    menus: MenuRepository = Depends(get_menu_repo),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    item = await UpdateMenuItem(menus, clock).execute(
        ctx,
        menu_id,
        MenuItemChanges(
            name=payload.name,
            price=payload.price,
            currency=payload.currency,
            category=payload.category,
            description=payload.description,
            is_available=payload.is_available,
            image_url=payload.image_url,
        ),
    )
    return ok(MenuItemRead.from_entity(item))


@router.delete("/{menu_id}", status_code=204)
async def delete_menu_item(
    menu_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    menus: MenuRepository = Depends(get_menu_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeleteMenuItem(menus, clock).execute(ctx, menu_id)
    return Response(status_code=204)
