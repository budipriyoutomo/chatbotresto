"""SQLAlchemy implementation of FaqRepository (tenant-scoped + SA get_by_id)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import FaqFilters
from app.domain.entities.faq import Faq
from app.infrastructure.db.models.catalog import FaqModel


def _to_entity(model: FaqModel) -> Faq:
    return Faq(
        id=model.id,
        tenant_id=model.tenant_id,
        brand_id=model.brand_id,
        outlet_id=model.outlet_id,
        question=model.question,
        answer=model.answer,
        is_active=model.is_active,
        sort_order=model.sort_order,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SqlAlchemyFaqRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, faq: Faq) -> Faq:
        model = FaqModel(
            id=faq.id,
            tenant_id=faq.tenant_id,
            brand_id=faq.brand_id,
            outlet_id=faq.outlet_id,
            question=faq.question,
            answer=faq.answer,
            is_active=faq.is_active,
            sort_order=faq.sort_order,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID, faq_id: UUID) -> Faq | None:
        stmt = select(FaqModel).where(
            FaqModel.id == faq_id,
            FaqModel.tenant_id == tenant_id,
            FaqModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_id(self, faq_id: UUID) -> Faq | None:
        stmt = select(FaqModel).where(FaqModel.id == faq_id, FaqModel.deleted_at.is_(None))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(
        self, tenant_id: UUID, filters: FaqFilters, limit: int, offset: int
    ) -> tuple[list[Faq], int]:
        conds: list[ColumnElement[bool]] = [
            FaqModel.tenant_id == tenant_id,
            FaqModel.deleted_at.is_(None),
        ]
        if filters.brand_id is not None:
            conds.append(FaqModel.brand_id == filters.brand_id)
        if filters.outlet_id is not None:
            conds.append(FaqModel.outlet_id == filters.outlet_id)
        if filters.is_active is not None:
            conds.append(FaqModel.is_active.is_(filters.is_active))
        total = (
            await self._session.execute(select(func.count()).select_from(FaqModel).where(*conds))
        ).scalar_one()
        stmt = (
            select(FaqModel)
            .where(*conds)
            .order_by(FaqModel.sort_order, FaqModel.created_at)
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], total

    async def list_for_outlet(
        self, tenant_id: UUID, brand_id: UUID, outlet_id: UUID
    ) -> Sequence[Faq]:
        stmt = (
            select(FaqModel)
            .where(
                FaqModel.tenant_id == tenant_id,
                FaqModel.brand_id == brand_id,
                FaqModel.deleted_at.is_(None),
                or_(FaqModel.outlet_id.is_(None), FaqModel.outlet_id == outlet_id),
            )
            .order_by(FaqModel.sort_order, FaqModel.created_at)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows]

    async def update(self, tenant_id: UUID, faq: Faq) -> Faq:
        model = await self._session.get(FaqModel, faq.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"faq {faq.id} not found in tenant {tenant_id}")
        model.question = faq.question
        model.answer = faq.answer
        model.is_active = faq.is_active
        model.sort_order = faq.sort_order
        model.deleted_at = faq.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
