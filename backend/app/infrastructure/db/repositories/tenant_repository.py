"""SQLAlchemy implementation of TenantRepository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.tenant import Tenant
from app.infrastructure.db.models.organization import TenantModel


def _to_entity(model: TenantModel) -> Tenant:
    return Tenant(
        id=model.id,
        name=model.name,
        slug=model.slug,
        status=model.status,
        settings=dict(model.settings),
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SqlAlchemyTenantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, tenant: Tenant) -> Tenant:
        model = TenantModel(
            id=tenant.id,
            name=tenant.name,
            slug=tenant.slug,
            status=tenant.status,
            settings=dict(tenant.settings),
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID) -> Tenant | None:
        model = await self._session.get(TenantModel, tenant_id)
        if model is None or model.deleted_at is not None:
            return None
        return _to_entity(model)

    async def get_by_slug(self, slug: str) -> Tenant | None:
        stmt = select(TenantModel).where(TenantModel.slug == slug, TenantModel.deleted_at.is_(None))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(self, limit: int, offset: int) -> tuple[list[Tenant], int]:
        base = TenantModel.deleted_at.is_(None)
        total = (
            await self._session.execute(select(func.count()).select_from(TenantModel).where(base))
        ).scalar_one()
        stmt = (
            select(TenantModel)
            .where(base)
            .order_by(TenantModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], total

    async def update(self, tenant: Tenant) -> Tenant:
        model = await self._session.get(TenantModel, tenant.id)
        if model is None:
            raise ValueError(f"tenant {tenant.id} vanished during update")
        model.name = tenant.name
        model.status = tenant.status
        model.settings = dict(tenant.settings)
        model.deleted_at = tenant.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
