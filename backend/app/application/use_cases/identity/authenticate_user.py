"""AuthenticateUser — verify credentials and issue a JWT pair (07 §3, E1-S3)."""

from __future__ import annotations

from dataclasses import dataclass

from app.application.ports.clock import Clock
from app.application.ports.repositories import TenantRepository, UserRepository
from app.application.ports.security import PasswordHasher, TokenClaims, TokenPair, TokenService
from app.domain.entities.user import User
from app.domain.errors import InvalidCredentials, TenantSuspended


@dataclass(frozen=True)
class LoginResult:
    tokens: TokenPair
    user: User


class AuthenticateUser:
    def __init__(
        self,
        users: UserRepository,
        tenants: TenantRepository,
        hasher: PasswordHasher,
        tokens: TokenService,
        clock: Clock,
    ) -> None:
        self._users = users
        self._tenants = tenants
        self._hasher = hasher
        self._tokens = tokens
        self._clock = clock

    async def execute(self, email: str, password: str) -> LoginResult:
        user = await self._users.get_by_email(email)
        # Generic failure for all credential problems so we never reveal which part was wrong.
        if user is None or not user.is_active or user.deleted_at is not None:
            raise InvalidCredentials("invalid email or password")
        if not self._hasher.verify(password, user.password_hash):
            raise InvalidCredentials("invalid email or password")

        if user.tenant_id is not None:
            tenant = await self._tenants.get(user.tenant_id)
            if tenant is None or not tenant.is_active():
                raise TenantSuspended("tenant is not active")

        now = self._clock.now()
        await self._users.touch_last_login(user.id, now)
        user.last_login_at = now

        claims = TokenClaims(user_id=user.id, role=user.role, tenant_id=user.tenant_id)
        return LoginResult(tokens=self._tokens.issue_pair(claims), user=user)
