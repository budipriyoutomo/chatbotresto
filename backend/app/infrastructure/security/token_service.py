"""JWT token service (PyJWT) — the TokenService port implementation (07 §1/§3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from app.application.ports.security import TokenClaims, TokenPair
from app.domain.errors import TokenExpired, TokenInvalid
from app.domain.value_objects.role import Role

_ACCESS = "access"
_REFRESH = "refresh"


class JwtTokenService:
    def __init__(
        self,
        secret_key: str,
        algorithm: str,
        access_expire_minutes: int,
        refresh_expire_days: int,
    ) -> None:
        self._secret = secret_key
        self._algorithm = algorithm
        self._access_delta = timedelta(minutes=access_expire_minutes)
        self._refresh_delta = timedelta(days=refresh_expire_days)

    @property
    def access_expires_in(self) -> int:
        return int(self._access_delta.total_seconds())

    def issue_pair(self, claims: TokenClaims) -> TokenPair:
        now = datetime.now(UTC)
        return TokenPair(
            access_token=self._encode(claims, _ACCESS, now, self._access_delta),
            refresh_token=self._encode(claims, _REFRESH, now, self._refresh_delta),
            expires_in=self.access_expires_in,
        )

    def decode_access(self, token: str) -> TokenClaims:
        return self._decode(token, _ACCESS)

    def decode_refresh(self, token: str) -> TokenClaims:
        return self._decode(token, _REFRESH)

    def _encode(self, claims: TokenClaims, kind: str, now: datetime, delta: timedelta) -> str:
        payload = {
            "sub": str(claims.user_id),
            "role": claims.role.value,
            "tenant_id": str(claims.tenant_id) if claims.tenant_id is not None else None,
            "type": kind,
            "iat": int(now.timestamp()),
            "exp": int((now + delta).timestamp()),
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def _decode(self, token: str, expected_kind: str) -> TokenClaims:
        try:
            payload = jwt.decode(token, self._secret, algorithms=[self._algorithm])
        except jwt.ExpiredSignatureError as exc:
            raise TokenExpired("token expired") from exc
        except jwt.PyJWTError as exc:
            raise TokenInvalid("token invalid") from exc
        if payload.get("type") != expected_kind:
            raise TokenInvalid(f"expected {expected_kind} token")
        raw_tenant = payload.get("tenant_id")
        return TokenClaims(
            user_id=UUID(payload["sub"]),
            role=Role(payload["role"]),
            tenant_id=UUID(raw_tenant) if raw_tenant else None,
        )
