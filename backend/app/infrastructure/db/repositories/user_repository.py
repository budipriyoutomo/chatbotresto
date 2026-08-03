"""SQLAlchemy implementation of UserRepository."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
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

    async def get_in_tenant(self, tenant_id: UUID, user_id: UUID) -> User | None:
        stmt = select(UserModel).where(
            UserModel.id == user_id,
            UserModel.tenant_id == tenant_id,
            UserModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(UserModel).where(UserModel.email == email, UserModel.deleted_at.is_(None))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list(self, tenant_id: UUID, limit: int, offset: int) -> tuple[list[User], int]:
        conds = [UserModel.tenant_id == tenant_id, UserModel.deleted_at.is_(None)]
        total = (
            await self._session.execute(select(func.count()).select_from(UserModel).where(*conds))
        ).scalar_one()
        stmt = select(UserModel).where(*conds).order_by(UserModel.email).limit(limit).offset(offset)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], int(total)

    async def update(self, user: User) -> User:
        model = await self._session.get(UserModel, user.id)
        if model is None:  # pragma: no cover - the caller loaded it moments ago
            raise ValueError("user disappeared")
        model.email = user.email
        model.password_hash = user.password_hash
        model.full_name = user.full_name
        model.role = user.role.value
        model.is_active = user.is_active
        model.deleted_at = user.deleted_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def set_brand_assignments(self, user_id: UUID, brand_ids: frozenset[UUID]) -> None:
        await self._replace_assignments(UserBrandAssignment, "brand_id", user_id, brand_ids)

    async def set_outlet_assignments(self, user_id: UUID, outlet_ids: frozenset[UUID]) -> None:
        await self._replace_assignments(UserOutletAssignment, "outlet_id", user_id, outlet_ids)

    async def _replace_assignments(
        self,
        model: type[UserBrandAssignment] | type[UserOutletAssignment],
        column: str,
        user_id: UUID,
        ids: frozenset[UUID],
    ) -> None:
        """Delete-then-insert: the set is the unit of truth, so a diff would only add a way for
        a revoked assignment to survive."""
        await self._session.execute(delete(model).where(model.user_id == user_id))
        for value in ids:
            self._session.add(model(user_id=user_id, **{column: value}))
        await self._session.flush()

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
