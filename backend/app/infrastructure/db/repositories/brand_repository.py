"""SQLAlchemy implementation of BrandRepository (tenant-scoped + SA get_by_id)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.brand import Brand
from app.infrastructure.db.models.organization import BrandModel


def _to_entity(model: BrandModel) -> Brand:
    return Brand(
        id=model.id,
        tenant_id=model.tenant_id,
        name=model.name,
        slug=model.slug,
        description=model.description,
        logo_url=model.logo_url,
        status=model.status,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SqlAlchemyBrandRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, brand: Brand) -> Brand:
        model = BrandModel(
            id=brand.id,
            tenant_id=brand.tenant_id,
            name=brand.name,
            slug=brand.slug,
            description=brand.description,
            logo_url=brand.logo_url,
            status=brand.status,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID, brand_id: UUID) -> Brand | None:
        stmt = select(BrandModel).where(
            BrandModel.id == brand_id,
            BrandModel.tenant_id == tenant_id,
            BrandModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_id(self, brand_id: UUID) -> Brand | None:
        stmt = select(BrandModel).where(BrandModel.id == brand_id, BrandModel.deleted_at.is_(None))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_slug(self, tenant_id: UUID, slug: str) -> Brand | None:
        stmt = select(BrandModel).where(
            BrandModel.tenant_id == tenant_id,
            BrandModel.slug == slug,
            BrandModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(
        self, tenant_id: UUID, limit: int, offset: int, *, only_ids: frozenset[UUID] | None = None
    ) -> tuple[list[Brand], int]:
        base = [BrandModel.tenant_id == tenant_id, BrandModel.deleted_at.is_(None)]
        if only_ids is not None:
            # `in_(())` is valid SQL and matches nothing — which is the right answer for a
            # manager with no assignments, and the reason None and empty stay distinct.
            base.append(BrandModel.id.in_(only_ids))
        total = (
            await self._session.execute(select(func.count()).select_from(BrandModel).where(*base))
        ).scalar_one()
        stmt = (
            select(BrandModel)
            .where(*base)
            .order_by(BrandModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], total

    async def update(self, tenant_id: UUID, brand: Brand) -> Brand:
        model = await self._session.get(BrandModel, brand.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"brand {brand.id} not found in tenant {tenant_id}")
        model.name = brand.name
        model.slug = brand.slug
        model.description = brand.description
        model.logo_url = brand.logo_url
        model.status = brand.status
        model.deleted_at = brand.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
