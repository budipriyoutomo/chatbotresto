"""SQLAlchemy implementation of MenuRepository (tenant-scoped + SA get_by_id)."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import MenuFilters
from app.domain.entities.menu_item import MenuItem
from app.domain.value_objects.money import Money
from app.infrastructure.db.models.catalog import MenuModel


def _to_entity(model: MenuModel) -> MenuItem:
    return MenuItem(
        id=model.id,
        tenant_id=model.tenant_id,
        brand_id=model.brand_id,
        outlet_id=model.outlet_id,
        name=model.name,
        price=Money(Decimal(model.price), model.currency),
        category=model.category,
        description=model.description,
        is_available=model.is_available,
        image_url=model.image_url,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


def like_escape(term: str) -> str:
    """Neutralise LIKE wildcards so a search for ``100%`` cannot match everything."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SqlAlchemyMenuRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, item: MenuItem) -> MenuItem:
        model = MenuModel(
            id=item.id,
            tenant_id=item.tenant_id,
            brand_id=item.brand_id,
            outlet_id=item.outlet_id,
            name=item.name,
            price=item.price.amount,
            currency=item.price.currency,
            category=item.category,
            description=item.description,
            is_available=item.is_available,
            image_url=item.image_url,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID, menu_id: UUID) -> MenuItem | None:
        stmt = select(MenuModel).where(
            MenuModel.id == menu_id,
            MenuModel.tenant_id == tenant_id,
            MenuModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_id(self, menu_id: UUID) -> MenuItem | None:
        stmt = select(MenuModel).where(MenuModel.id == menu_id, MenuModel.deleted_at.is_(None))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(
        self, tenant_id: UUID, filters: MenuFilters, limit: int, offset: int
    ) -> tuple[list[MenuItem], int]:
        conds: list[ColumnElement[bool]] = [
            MenuModel.tenant_id == tenant_id,
            MenuModel.deleted_at.is_(None),
        ]
        if filters.brand_id is not None:
            conds.append(MenuModel.brand_id == filters.brand_id)
        if filters.outlet_id is not None:
            conds.append(MenuModel.outlet_id == filters.outlet_id)
        if filters.category is not None:
            conds.append(MenuModel.category == filters.category)
        if filters.is_available is not None:
            conds.append(MenuModel.is_available.is_(filters.is_available))
        if filters.search:
            conds.append(MenuModel.name.ilike(f"%{like_escape(filters.search)}%", escape="\\"))
        total = (
            await self._session.execute(select(func.count()).select_from(MenuModel).where(*conds))
        ).scalar_one()
        stmt = select(MenuModel).where(*conds).order_by(MenuModel.name).limit(limit).offset(offset)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], total

    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[MenuItem]:
        stmt = (
            select(MenuModel)
            .where(
                MenuModel.tenant_id == tenant_id,
                MenuModel.brand_id == brand_id,
                MenuModel.deleted_at.is_(None),
                or_(MenuModel.outlet_id.is_(None), MenuModel.outlet_id == outlet_id),
            )
            .order_by(MenuModel.category, MenuModel.name)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows]

    async def update(self, tenant_id: UUID, item: MenuItem) -> MenuItem:
        model = await self._session.get(MenuModel, item.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"menu item {item.id} not found in tenant {tenant_id}")
        model.name = item.name
        model.price = item.price.amount
        model.currency = item.price.currency
        model.category = item.category
        model.description = item.description
        model.is_available = item.is_available
        model.image_url = item.image_url
        model.deleted_at = item.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
