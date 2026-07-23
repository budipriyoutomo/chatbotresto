"""API e2e harness — real FastAPI app wired to in-memory fakes via dependency overrides.

Runs without Postgres: repository providers are overridden with the fakes from tests.fakes,
and a real JwtTokenService (test secret) mints/decodes tokens so the auth path is exercised
end to end. Repository/DB integration is covered separately by tests/integration.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest

from app.api import deps
from app.application.ports.security import TokenClaims
from app.domain.entities.user import User
from app.domain.value_objects.role import Role
from app.infrastructure.security.token_service import JwtTokenService
from app.main import create_app
from tests.fakes import (
    FakeBrandRepository,
    FakeClock,
    FakeHasher,
    FakeLoginThrottle,
    FakeOutletRepository,
    FakeTenantRepository,
    FakeUserRepository,
)


@dataclass
class Harness:
    client: httpx.AsyncClient
    tenants: FakeTenantRepository
    brands: FakeBrandRepository
    outlets: FakeOutletRepository
    users: FakeUserRepository
    throttle: FakeLoginThrottle
    tokens: JwtTokenService

    def auth(self, user: User) -> dict[str, str]:
        claims = TokenClaims(user_id=user.id, role=user.role, tenant_id=user.tenant_id)
        token = self.tokens.issue_pair(claims).access_token
        return {"Authorization": f"Bearer {token}"}


def make_user(role: Role, tenant_id: uuid.UUID | None, email: str, password: str) -> User:
    return User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=email,
        password_hash=FakeHasher().hash(password),
        full_name=f"{role.value} user",
        role=role,
    )


@pytest.fixture
async def api() -> AsyncIterator[Harness]:
    tenants = FakeTenantRepository()
    brands = FakeBrandRepository()
    outlets = FakeOutletRepository()
    users = FakeUserRepository()
    throttle = FakeLoginThrottle()
    tokens = JwtTokenService("test-secret-key-at-least-32-bytes-long", "HS256", 60, 14)

    app = create_app()
    app.dependency_overrides[deps.get_tenant_repo] = lambda: tenants
    app.dependency_overrides[deps.get_brand_repo] = lambda: brands
    app.dependency_overrides[deps.get_outlet_repo] = lambda: outlets
    app.dependency_overrides[deps.get_user_repo] = lambda: users
    app.dependency_overrides[deps.get_throttle] = lambda: throttle
    app.dependency_overrides[deps.get_hasher] = lambda: FakeHasher()
    app.dependency_overrides[deps.get_token_service] = lambda: tokens
    app.dependency_overrides[deps.get_clock] = lambda: FakeClock()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield Harness(client, tenants, brands, outlets, users, throttle, tokens)
