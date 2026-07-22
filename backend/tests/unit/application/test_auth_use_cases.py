"""E1-S3: authentication use cases — login, refresh, current-user, with fake ports."""

import uuid

import pytest

from app.application.context import RequestContext
from app.application.use_cases.identity.authenticate_user import AuthenticateUser
from app.application.use_cases.identity.get_current_user import GetCurrentUser
from app.application.use_cases.identity.refresh_token import RefreshAccessToken
from app.domain.entities.tenant import Tenant
from app.domain.entities.user import User
from app.domain.errors import InvalidCredentials, TenantSuspended, TokenInvalid
from app.domain.value_objects.role import Role
from tests.fakes import (
    FakeClock,
    FakeHasher,
    FakeTenantRepository,
    FakeTokenService,
    FakeUserRepository,
)

TENANT_ID = uuid.uuid4()


def make_ta(email: str = "ta@resto.io", password: str = "supersecret12") -> User:
    return User(
        id=uuid.uuid4(),
        tenant_id=TENANT_ID,
        email=email,
        password_hash=FakeHasher().hash(password),
        full_name="Tenant Admin",
        role=Role.TENANT_ADMIN,
    )


def build_login(users: list[User], tenants: list[Tenant]) -> AuthenticateUser:
    return AuthenticateUser(
        users=FakeUserRepository(users),
        tenants=FakeTenantRepository(tenants),
        hasher=FakeHasher(),
        tokens=FakeTokenService(),
        clock=FakeClock(),
    )


class TestAuthenticateUser:
    async def test_valid_login_returns_tokens_and_records_last_login(self) -> None:
        user = make_ta()
        tenant = Tenant(id=TENANT_ID, name="Grup", slug="grup")
        login = build_login([user], [tenant])

        result = await login.execute(email="ta@resto.io", password="supersecret12")

        assert result.tokens.access_token
        assert result.tokens.refresh_token
        assert result.user.last_login_at is not None

    async def test_wrong_password_raises_invalid_credentials(self) -> None:
        user = make_ta()
        tenant = Tenant(id=TENANT_ID, name="Grup", slug="grup")
        login = build_login([user], [tenant])

        with pytest.raises(InvalidCredentials):
            await login.execute(email="ta@resto.io", password="wrong")

    async def test_unknown_email_raises_invalid_credentials(self) -> None:
        login = build_login([], [])
        with pytest.raises(InvalidCredentials):
            await login.execute(email="nobody@resto.io", password="whatever12345")

    async def test_inactive_user_raises_invalid_credentials(self) -> None:
        user = make_ta()
        user.is_active = False
        tenant = Tenant(id=TENANT_ID, name="Grup", slug="grup")
        login = build_login([user], [tenant])

        with pytest.raises(InvalidCredentials):
            await login.execute(email="ta@resto.io", password="supersecret12")

    async def test_suspended_tenant_blocks_login(self) -> None:
        user = make_ta()
        tenant = Tenant(id=TENANT_ID, name="Grup", slug="grup", status="suspended")
        login = build_login([user], [tenant])

        with pytest.raises(TenantSuspended):
            await login.execute(email="ta@resto.io", password="supersecret12")

    async def test_super_admin_without_tenant_can_login(self) -> None:
        sa = User(
            id=uuid.uuid4(),
            tenant_id=None,
            email="sa@platform.io",
            password_hash=FakeHasher().hash("platformpass12"),
            full_name="Platform Admin",
            role=Role.SUPER_ADMIN,
        )
        login = build_login([sa], [])
        result = await login.execute(email="sa@platform.io", password="platformpass12")
        assert result.tokens.access_token


class TestRefreshAccessToken:
    async def test_valid_refresh_returns_new_pair(self) -> None:
        user = make_ta()
        tenant = Tenant(id=TENANT_ID, name="Grup", slug="grup")
        tokens = FakeTokenService()
        login = AuthenticateUser(
            users=FakeUserRepository([user]),
            tenants=FakeTenantRepository([tenant]),
            hasher=FakeHasher(),
            tokens=tokens,
            clock=FakeClock(),
        )
        issued = await login.execute(email="ta@resto.io", password="supersecret12")

        refresh = RefreshAccessToken(tokens=tokens, users=FakeUserRepository([user]))
        new_pair = await refresh.execute(refresh_token=issued.tokens.refresh_token)
        assert new_pair.access_token

    async def test_access_token_rejected_as_refresh(self) -> None:
        user = make_ta()
        tokens = FakeTokenService()
        login = AuthenticateUser(
            users=FakeUserRepository([user]),
            tenants=FakeTenantRepository([Tenant(id=TENANT_ID, name="G", slug="g")]),
            hasher=FakeHasher(),
            tokens=tokens,
            clock=FakeClock(),
        )
        issued = await login.execute(email="ta@resto.io", password="supersecret12")

        refresh = RefreshAccessToken(tokens=tokens, users=FakeUserRepository([user]))
        with pytest.raises(TokenInvalid):
            await refresh.execute(refresh_token=issued.tokens.access_token)


class TestGetCurrentUser:
    async def test_returns_profile_with_assignments(self) -> None:
        user = make_ta()
        repo = FakeUserRepository([user])
        ctx = RequestContext(user_id=user.id, role=Role.TENANT_ADMIN, tenant_id=TENANT_ID)

        profile = await GetCurrentUser(users=repo).execute(ctx)
        assert profile.user.id == user.id
        assert profile.brand_ids == frozenset()
