"""SQLAlchemy implementation of OutletRepository (tenant-scoped + SA get_by_id)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.outlet import Outlet
from app.infrastructure.db.models.organization import OutletModel


def _to_entity(model: OutletModel) -> Outlet:
    return Outlet(
        id=model.id,
        tenant_id=model.tenant_id,
        brand_id=model.brand_id,
        name=model.name,
        slug=model.slug,
        address=model.address,
        city=model.city,
        latitude=model.latitude,
        longitude=model.longitude,
        phone=model.phone,
        opening_hours=dict(model.opening_hours),
        timezone=model.timezone,
        status=model.status,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SqlAlchemyOutletRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, outlet: Outlet) -> Outlet:
        model = OutletModel(
            id=outlet.id,
            tenant_id=outlet.tenant_id,
            brand_id=outlet.brand_id,
            name=outlet.name,
            slug=outlet.slug,
            address=outlet.address,
            city=outlet.city,
            latitude=outlet.latitude,
            longitude=outlet.longitude,
            phone=outlet.phone,
            opening_hours=dict(outlet.opening_hours),
            timezone=outlet.timezone,
            status=outlet.status,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID, outlet_id: UUID) -> Outlet | None:
        stmt = select(OutletModel).where(
            OutletModel.id == outlet_id,
            OutletModel.tenant_id == tenant_id,
            OutletModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_id(self, outlet_id: UUID) -> Outlet | None:
        stmt = select(OutletModel).where(
            OutletModel.id == outlet_id, OutletModel.deleted_at.is_(None)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_slug(self, tenant_id: UUID, brand_id: UUID, slug: str) -> Outlet | None:
        stmt = select(OutletModel).where(
            OutletModel.tenant_id == tenant_id,
            OutletModel.brand_id == brand_id,
            OutletModel.slug == slug,
            OutletModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(
        self,
        tenant_id: UUID,
        brand_id: UUID | None,
        limit: int,
        offset: int,
        *,
        only_brand_ids: frozenset[UUID] | None = None,
        only_ids: frozenset[UUID] | None = None,
    ) -> tuple[list[Outlet], int]:
        conds = [OutletModel.tenant_id == tenant_id, OutletModel.deleted_at.is_(None)]
        if brand_id is not None:
            conds.append(OutletModel.brand_id == brand_id)
        # An empty set matches nothing on purpose — see BrandRepository.list.
        if only_brand_ids is not None:
            conds.append(OutletModel.brand_id.in_(only_brand_ids))
        if only_ids is not None:
            conds.append(OutletModel.id.in_(only_ids))
        total = (
            await self._session.execute(select(func.count()).select_from(OutletModel).where(*conds))
        ).scalar_one()
        stmt = (
            select(OutletModel)
            .where(*conds)
            .order_by(OutletModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], total

    async def update(self, tenant_id: UUID, outlet: Outlet) -> Outlet:
        model = await self._session.get(OutletModel, outlet.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"outlet {outlet.id} not found in tenant {tenant_id}")
        model.name = outlet.name
        model.slug = outlet.slug
        model.address = outlet.address
        model.city = outlet.city
        model.latitude = outlet.latitude
        model.longitude = outlet.longitude
        model.phone = outlet.phone
        model.opening_hours = dict(outlet.opening_hours)
        model.timezone = outlet.timezone
        model.status = outlet.status
        model.deleted_at = outlet.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
