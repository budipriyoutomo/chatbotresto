"""SQLAlchemy implementation of UserRepository."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.user import User
from app.domain.value_objects.role import Role
from app.infrastructure.db.models.identity import (
    UserBrandAssignment,
    UserModel,
    UserOutletAssignment,
)


def _to_entity(model: UserModel) -> User:
    return User(
        id=model.id,
        tenant_id=model.tenant_id,
        email=model.email,
        password_hash=model.password_hash,
        full_name=model.full_name,
        role=Role(model.role),
        is_active=model.is_active,
        last_login_at=model.last_login_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
        deleted_at=model.deleted_at,
    )


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user: User) -> User:
        model = UserModel(
            id=user.id,
            tenant_id=user.tenant_id,
            email=user.email,
            password_hash=user.password_hash,
            full_name=user.full_name,
            role=user.role.value,
            is_active=user.is_active,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        if model is None or model.deleted_at is not None:
            return None
        return _to_entity(model)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(UserModel).where(UserModel.email == email, UserModel.deleted_at.is_(None))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def touch_last_login(self, user_id: UUID, when: datetime) -> None:
        await self._session.execute(
            update(UserModel).where(UserModel.id == user_id).values(last_login_at=when)
        )

    async def brand_ids_for(self, user_id: UUID) -> frozenset[UUID]:
        stmt = select(UserBrandAssignment.brand_id).where(UserBrandAssignment.user_id == user_id)
        rows = (await self._session.execute(stmt)).scalars().all()
        return frozenset(rows)

    async def outlet_ids_for(self, user_id: UUID) -> frozenset[UUID]:
        stmt = select(UserOutletAssignment.outlet_id).where(UserOutletAssignment.user_id == user_id)
        rows = (await self._session.execute(stmt)).scalars().all()
        return frozenset(rows)
