"""Unit tests for the real security implementations (argon2, JWT, login throttle)."""

from __future__ import annotations

import uuid

import pytest

from app.application.ports.security import TokenClaims
from app.domain.errors import RateLimitExceeded, TokenExpired, TokenInvalid
from app.domain.value_objects.role import Role
from app.infrastructure.security.login_throttle import InMemoryLoginThrottle
from app.infrastructure.security.password_hasher import Argon2PasswordHasher
from app.infrastructure.security.token_service import JwtTokenService

SECRET = "unit-test-secret-key-32-bytes-min-length"


class TestArgon2PasswordHasher:
    def test_hash_then_verify_true(self) -> None:
        hasher = Argon2PasswordHasher()
        digest = hasher.hash("s3cret-password")
        assert digest != "s3cret-password"
        assert hasher.verify("s3cret-password", digest) is True

    def test_verify_wrong_password_false(self) -> None:
        hasher = Argon2PasswordHasher()
        digest = hasher.hash("s3cret-password")
        assert hasher.verify("nope", digest) is False

    def test_verify_malformed_hash_false(self) -> None:
        assert Argon2PasswordHasher().verify("x", "not-a-valid-argon2-hash") is False


class TestJwtTokenService:
    def _service(self, access_minutes: int = 60) -> JwtTokenService:
        return JwtTokenService(SECRET, "HS256", access_minutes, 14)

    def test_roundtrip_with_tenant(self) -> None:
        service = self._service()
        claims = TokenClaims(user_id=uuid.uuid4(), role=Role.TENANT_ADMIN, tenant_id=uuid.uuid4())
        pair = service.issue_pair(claims)
        decoded = service.decode_access(pair.access_token)
        assert decoded.user_id == claims.user_id
        assert decoded.tenant_id == claims.tenant_id

    def test_roundtrip_super_admin_without_tenant(self) -> None:
        service = self._service()
        claims = TokenClaims(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, tenant_id=None)
        pair = service.issue_pair(claims)
        assert service.decode_refresh(pair.refresh_token).tenant_id is None

    def test_access_token_rejected_as_refresh(self) -> None:
        service = self._service()
        claims = TokenClaims(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, tenant_id=None)
        pair = service.issue_pair(claims)
        with pytest.raises(TokenInvalid):
            service.decode_refresh(pair.access_token)

    def test_expired_token_raises(self) -> None:
        service = self._service(access_minutes=-1)
        claims = TokenClaims(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, tenant_id=None)
        pair = service.issue_pair(claims)
        with pytest.raises(TokenExpired):
            service.decode_access(pair.access_token)

    def test_tampered_token_raises(self) -> None:
        service = self._service()
        with pytest.raises(TokenInvalid):
            service.decode_access("not.a.jwt")


class TestInMemoryLoginThrottle:
    def test_allows_until_limit_then_blocks(self) -> None:
        throttle = InMemoryLoginThrottle(max_failures=3, window_seconds=100)
        key = "user@x:127.0.0.1"
        for _ in range(3):
            throttle.check(key)
            throttle.record_failure(key)
        with pytest.raises(RateLimitExceeded):
            throttle.check(key)

    def test_reset_clears_failures(self) -> None:
        throttle = InMemoryLoginThrottle(max_failures=1, window_seconds=100)
        key = "user@x:127.0.0.1"
        throttle.record_failure(key)
        throttle.reset(key)
        throttle.check(key)  # no raise
