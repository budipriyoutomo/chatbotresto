"""SQLAlchemy implementation of PromotionRepository (tenant-scoped + SA get_by_id)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import PromotionFilters
from app.domain.entities.promotion import Promotion
from app.infrastructure.db.models.catalog import PromotionModel


def _to_entity(model: PromotionModel) -> Promotion:
    return Promotion(
        id=model.id,
        tenant_id=model.tenant_id,
        brand_id=model.brand_id,
        outlet_id=model.outlet_id,
        title=model.title,
        description=model.description,
        starts_at=model.starts_at,
        ends_at=model.ends_at,
        is_active=model.is_active,
        terms=model.terms,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SqlAlchemyPromotionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, promotion: Promotion) -> Promotion:
        model = PromotionModel(
            id=promotion.id,
            tenant_id=promotion.tenant_id,
            brand_id=promotion.brand_id,
            outlet_id=promotion.outlet_id,
            title=promotion.title,
            description=promotion.description,
            starts_at=promotion.starts_at,
            ends_at=promotion.ends_at,
            is_active=promotion.is_active,
            terms=promotion.terms,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID, promotion_id: UUID) -> Promotion | None:
        stmt = select(PromotionModel).where(
            PromotionModel.id == promotion_id,
            PromotionModel.tenant_id == tenant_id,
            PromotionModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_id(self, promotion_id: UUID) -> Promotion | None:
        stmt = select(PromotionModel).where(
            PromotionModel.id == promotion_id, PromotionModel.deleted_at.is_(None)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(
        self, tenant_id: UUID, filters: PromotionFilters, limit: int, offset: int
    ) -> tuple[list[Promotion], int]:
        conds: list[ColumnElement[bool]] = [
            PromotionModel.tenant_id == tenant_id,
            PromotionModel.deleted_at.is_(None),
        ]
        if filters.brand_id is not None:
            conds.append(PromotionModel.brand_id == filters.brand_id)
        if filters.outlet_id is not None:
            conds.append(PromotionModel.outlet_id == filters.outlet_id)
        if filters.active is not None and filters.running_at is not None:
            # Same predicate as Promotion.is_running_at — kept in sync by the integration test.
            running = and_(
                PromotionModel.is_active.is_(True),
                PromotionModel.starts_at <= filters.running_at,
                or_(
                    PromotionModel.ends_at.is_(None),
                    PromotionModel.ends_at >= filters.running_at,
                ),
            )
            conds.append(running if filters.active else ~running)
        total = (
            await self._session.execute(
                select(func.count()).select_from(PromotionModel).where(*conds)
            )
        ).scalar_one()
        stmt = (
            select(PromotionModel)
            .where(*conds)
            .order_by(PromotionModel.starts_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], total

    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[Promotion]:
        stmt = (
            select(PromotionModel)
            .where(
                PromotionModel.tenant_id == tenant_id,
                PromotionModel.brand_id == brand_id,
                PromotionModel.deleted_at.is_(None),
                or_(PromotionModel.outlet_id.is_(None), PromotionModel.outlet_id == outlet_id),
            )
            .order_by(PromotionModel.starts_at.desc())
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows]

    async def update(self, tenant_id: UUID, promotion: Promotion) -> Promotion:
        model = await self._session.get(PromotionModel, promotion.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"promotion {promotion.id} not found in tenant {tenant_id}")
        model.title = promotion.title
        model.description = promotion.description
        model.starts_at = promotion.starts_at
        model.ends_at = promotion.ends_at
        model.is_active = promotion.is_active
        model.terms = promotion.terms
        model.deleted_at = promotion.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
