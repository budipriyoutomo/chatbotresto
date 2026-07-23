"""GetCurrentUser — resolve the /auth/me profile and assignment scope (07 §3)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.context import RequestContext
from app.application.ports.repositories import UserRepository
from app.domain.entities.user import User
from app.domain.errors import TokenInvalid


@dataclass(frozen=True)
class UserProfile:
    user: User
    brand_ids: frozenset[UUID]
    outlet_ids: frozenset[UUID]


class GetCurrentUser:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(self, context: RequestContext) -> UserProfile:
        user = await self._users.get(context.user_id)
        if user is None or not user.is_active or user.deleted_at is not None:
            raise TokenInvalid("user no longer valid")
        return UserProfile(
            user=user,
            brand_ids=await self._users.brand_ids_for(user.id),
            outlet_ids=await self._users.outlet_ids_for(user.id),
        )
