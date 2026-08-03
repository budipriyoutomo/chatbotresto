"""Menu CRUD use cases (E3-S1, 07 §4). Brand-level rows are defaults; outlet rows override."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    MenuFilters,
    MenuRepository,
    OutletRepository,
)
from app.application.use_cases.catalog.scope import (
    require_catalog_write,
    resolve_catalog_parent,
    resolve_list_scope,
)
from app.domain.entities.menu_item import MenuItem
from app.domain.errors import EntityNotFound
from app.domain.value_objects.money import DEFAULT_CURRENCY, Money


@dataclass(frozen=True)
class NewMenuItem:
    brand_id: UUID
    name: str
    price: Decimal
    currency: str = DEFAULT_CURRENCY
    outlet_id: UUID | None = None
    category: str | None = None
    description: str | None = None
    is_available: bool = True
    image_url: str | None = None


@dataclass(frozen=True)
class MenuItemChanges:
    name: str | None = None
    price: Decimal | None = None
    currency: str | None = None
    category: str | None = None
    description: str | None = None
    is_available: bool | None = None
    image_url: str | None = None


class CreateMenuItem:
    def __init__(
        self,
        menus: MenuRepository,
        brands: BrandRepository,
        outlets: OutletRepository,
        clock: Clock,
    ) -> None:
        self._menus = menus
        self._brands = brands
        self._outlets = outlets
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewMenuItem) -> MenuItem:
        parent = await resolve_catalog_parent(
            self._brands, self._outlets, ctx, data.brand_id, data.outlet_id
        )
        require_catalog_write(ctx, parent.brand_id, parent.outlet_id)
        now = self._clock.now()
        item = MenuItem(
            id=uuid4(),
            tenant_id=parent.tenant_id,
            brand_id=parent.brand_id,
            outlet_id=parent.outlet_id,
            name=data.name,
            price=Money(data.price, data.currency),
            category=data.category,
            description=data.description,
            is_available=data.is_available,
            image_url=data.image_url,
            created_at=now,
            updated_at=now,
        )
        return await self._menus.add(item)


class ListMenuItems:
    def __init__(self, menus: MenuRepository) -> None:
        self._menus = menus

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        filters: MenuFilters,
        page: int,
        per_page: int,
    ) -> tuple[list[MenuItem], int]:
        scope = resolve_list_scope(ctx, tenant_id)
        return await self._menus.list(scope, filters, limit=per_page, offset=(page - 1) * per_page)


class GetMenuItem:
    def __init__(self, menus: MenuRepository) -> None:
        self._menus = menus

    async def execute(self, ctx: RequestContext, menu_id: UUID) -> MenuItem:
        return await _load_scoped(self._menus, ctx, menu_id)


class UpdateMenuItem:
    def __init__(self, menus: MenuRepository, clock: Clock) -> None:
        self._menus = menus
        self._clock = clock

    async def execute(
        self, ctx: RequestContext, menu_id: UUID, changes: MenuItemChanges
    ) -> MenuItem:
        item = await _load_scoped(self._menus, ctx, menu_id)
        require_catalog_write(ctx, item.brand_id, item.outlet_id)
        if changes.price is not None or changes.currency is not None:
            item.price = Money(
                changes.price if changes.price is not None else item.price.amount,
                changes.currency if changes.currency is not None else item.price.currency,
            )
        if changes.name is not None:
            item.name = changes.name
        if changes.category is not None:
            item.category = changes.category
        if changes.description is not None:
            item.description = changes.description
        if changes.is_available is not None:
            item.is_available = changes.is_available
        if changes.image_url is not None:
            item.image_url = changes.image_url
        item.updated_at = self._clock.now()
        return await self._menus.update(item.tenant_id, item)


class DeleteMenuItem:
    def __init__(self, menus: MenuRepository, clock: Clock) -> None:
        self._menus = menus
        self._clock = clock

    async def execute(self, ctx: RequestContext, menu_id: UUID) -> None:
        item = await _load_scoped(self._menus, ctx, menu_id)
        require_catalog_write(ctx, item.brand_id, item.outlet_id)
        now = self._clock.now()
        item.deleted_at = now
        item.updated_at = now
        await self._menus.update(item.tenant_id, item)


async def _load_scoped(menus: MenuRepository, ctx: RequestContext, menu_id: UUID) -> MenuItem:
    item = (
        await menus.get_by_id(menu_id)
        if ctx.is_super_admin
        else await menus.get(ctx.require_tenant_id(), menu_id)
    )
    if item is None:
        raise EntityNotFound("menu item not found")
    return item
