"""E1-S3/E1-S4: auth endpoints end to end (login, refresh, me, throttle, 401)."""

from __future__ import annotations

import uuid

from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user


async def test_login_success_returns_tokens(api: Harness) -> None:
    sa = make_user(Role.SUPER_ADMIN, None, "sa@platform.io", "platformpass12")
    await api.users.add(sa)

    resp = await api.client.post(
        "/api/v1/auth/login", json={"email": "sa@platform.io", "password": "platformpass12"}
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["access_token"]
    assert data["user"]["role"] == "super_admin"


async def test_login_wrong_password_is_401(api: Harness) -> None:
    sa = make_user(Role.SUPER_ADMIN, None, "sa@platform.io", "platformpass12")
    await api.users.add(sa)

    resp = await api.client.post(
        "/api/v1/auth/login", json={"email": "sa@platform.io", "password": "nope"}
    )

    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"


async def test_login_throttled_after_five_failures(api: Harness) -> None:
    sa = make_user(Role.SUPER_ADMIN, None, "sa@platform.io", "platformpass12")
    await api.users.add(sa)
    body = {"email": "sa@platform.io", "password": "wrong"}

    for _ in range(5):
        assert (await api.client.post("/api/v1/auth/login", json=body)).status_code == 401
    resp = await api.client.post("/api/v1/auth/login", json=body)

    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


async def test_login_invalid_email_is_422(api: Harness) -> None:
    resp = await api.client.post(
        "/api/v1/auth/login", json={"email": "not-an-email", "password": "x"}
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_me_returns_profile(api: Harness) -> None:
    ta = make_user(Role.TENANT_ADMIN, uuid.uuid4(), "ta@resto.io", "supersecret12")
    await api.users.add(ta)

    resp = await api.client.get("/api/v1/auth/me", headers=api.auth(ta))

    assert resp.status_code == 200
    assert resp.json()["data"]["user"]["email"] == "ta@resto.io"


async def test_me_without_token_is_401(api: Harness) -> None:
    resp = await api.client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_refresh_returns_new_access_token(api: Harness) -> None:
    sa = make_user(Role.SUPER_ADMIN, None, "sa@platform.io", "platformpass12")
    await api.users.add(sa)
    login = await api.client.post(
        "/api/v1/auth/login", json={"email": "sa@platform.io", "password": "platformpass12"}
    )
    refresh_token = login.json()["data"]["refresh_token"]

    resp = await api.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})

    assert resp.status_code == 200
    assert resp.json()["data"]["access_token"]
