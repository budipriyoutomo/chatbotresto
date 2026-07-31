"""Security ports — password hashing, JWT issuing/decoding, and login throttling.

Implementations live in infrastructure (argon2, PyJWT). Kept as Protocols so the application
layer never imports a crypto/JWT SDK directly (04 §3.2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.domain.value_objects.role import Role


@dataclass(frozen=True)
class TokenClaims:
    user_id: UUID
    role: Role
    tenant_id: UUID | None


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password: str, password_hash: str) -> bool: ...


class TokenService(Protocol):
    def issue_pair(self, claims: TokenClaims) -> TokenPair: ...
    def decode_access(self, token: str) -> TokenClaims: ...
    def decode_refresh(self, token: str) -> TokenClaims: ...


class SecretGenerator(Protocol):
    def generate(self) -> str:
        """Return a fresh cryptographically random secret (e.g. a webhook secret)."""
        ...


class LoginThrottle(Protocol):
    def check(self, key: str) -> None:
        """Raise RateLimitExceeded if the key is currently locked out."""
        ...

    def record_failure(self, key: str) -> None: ...
    def reset(self, key: str) -> None: ...
