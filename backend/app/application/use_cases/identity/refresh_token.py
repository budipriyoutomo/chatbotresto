"""RefreshAccessToken — exchange a valid refresh token for a fresh pair (07 §3)."""

from __future__ import annotations

from app.application.ports.repositories import UserRepository
from app.application.ports.security import TokenClaims, TokenPair, TokenService
from app.domain.errors import TokenInvalid


class RefreshAccessToken:
    def __init__(self, tokens: TokenService, users: UserRepository) -> None:
        self._tokens = tokens
        self._users = users

    async def execute(self, refresh_token: str) -> TokenPair:
        claims = self._tokens.decode_refresh(refresh_token)
        user = await self._users.get(claims.user_id)
        if user is None or not user.is_active or user.deleted_at is not None:
            raise TokenInvalid("user no longer valid")
        fresh = TokenClaims(user_id=user.id, role=user.role, tenant_id=user.tenant_id)
        return self._tokens.issue_pair(fresh)
