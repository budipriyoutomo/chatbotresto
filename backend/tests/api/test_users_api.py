"""E2-S4: /users end to end — amplop, RBAC, scope 404, dan hash tak pernah keluar."""

from __future__ import annotations

import uuid
from typing import Any

from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()
USERS = "/api/v1/users"
PASSWORD = "kata-sandi-panjang"


async def _auth(
    api: Harness, role: Role, tenant_id: uuid.UUID | None, email: str
) -> dict[str, str]:
    user = make_user(role, None if role is Role.SUPER_ADMIN else tenant_id, email, PASSWORD)
    await api.users.add(user)
    return api.auth(user)


async def _outlet(api: Harness, tenant_id: uuid.UUID, slug: str) -> Outlet:
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=tenant_id, name=slug, slug=f"brand-{slug}")
    )
    return await api.outlets.add(
        Outlet(id=uuid.uuid4(), tenant_id=tenant_id, brand_id=brand.id, name=slug, slug=slug)
    )


def _payload(**kw: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "email": "staff@a.io",
        "password": PASSWORD,
        "full_name": "Staff A",
        "role": Role.OUTLET_MANAGER.value,
    }
    body.update(kw)
    return body


async def test_unauthenticated_request_is_401(api: Harness) -> None:
    assert (await api.client.get(USERS)).status_code == 401


async def test_tenant_admin_creates_a_user_in_their_tenant(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta@a.io")
    outlet = await _outlet(api, TENANT_A, "sudirman")

    resp = await api.client.post(USERS, json=_payload(outlet_ids=[str(outlet.id)]), headers=headers)

    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    assert data["tenant_id"] == str(TENANT_A)
    assert data["role"] == "outlet_manager"
    assert resp.json()["meta"] == {}


async def test_password_and_hash_never_appear_in_any_response(api: Harness) -> None:
    """The most valuable secret in this table must not leak through the read model."""
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta2@a.io")

    created = await api.client.post(USERS, json=_payload(email="s2@a.io"), headers=headers)
    listed = await api.client.get(USERS, headers=headers)
    fetched = await api.client.get(f"{USERS}/{created.json()['data']['id']}", headers=headers)

    for response in (created, listed, fetched):
        assert "password" not in response.text
        assert "hashed::" not in response.text


async def test_tenant_admin_cannot_create_a_super_admin(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta3@a.io")

    resp = await api.client.post(
        USERS, json=_payload(email="evil@a.io", role="super_admin"), headers=headers
    )

    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_brand_manager_cannot_touch_users_at_all(api: Harness) -> None:
    headers = await _auth(api, Role.BRAND_MANAGER, TENANT_A, "bm@a.io")

    listed = await api.client.get(USERS, headers=headers)
    created = await api.client.post(USERS, json=_payload(email="x@a.io"), headers=headers)

    assert listed.status_code == 403
    assert created.status_code == 403


async def test_short_password_is_rejected_by_the_schema(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta4@a.io")

    resp = await api.client.post(USERS, json=_payload(password="pendek"), headers=headers)

    assert resp.status_code == 422


async def test_duplicate_email_is_409(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta5@a.io")
    await api.client.post(USERS, json=_payload(email="dup@a.io"), headers=headers)

    resp = await api.client.post(USERS, json=_payload(email="dup@a.io"), headers=headers)

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "RESOURCE_CONFLICT"


async def test_assigning_an_outlet_of_another_tenant_is_404(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta6@a.io")
    foreign = await _outlet(api, TENANT_B, "thamrin")

    resp = await api.client.post(
        USERS, json=_payload(email="x2@a.io", outlet_ids=[str(foreign.id)]), headers=headers
    )

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


async def test_reading_a_user_of_another_tenant_is_404(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta7@a.io")
    outsider = make_user(Role.TENANT_ADMIN, TENANT_B, "outsider@b.io", PASSWORD)
    await api.users.add(outsider)

    resp = await api.client.get(f"{USERS}/{outsider.id}", headers=headers)

    assert resp.status_code == 404


async def test_list_only_shows_the_callers_tenant(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta8@a.io")
    await api.users.add(make_user(Role.TENANT_ADMIN, TENANT_B, "outsider2@b.io", PASSWORD))

    resp = await api.client.get(USERS, headers=headers)

    emails = {row["email"] for row in resp.json()["data"]}
    assert emails == {"ta8@a.io"}


async def test_update_and_soft_delete(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, TENANT_A, "ta9@a.io")
    created = (
        await api.client.post(USERS, json=_payload(email="s9@a.io"), headers=headers)
    ).json()["data"]

    patched = await api.client.patch(
        f"{USERS}/{created['id']}", json={"full_name": "Nama Baru"}, headers=headers
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["full_name"] == "Nama Baru"

    deleted = await api.client.delete(f"{USERS}/{created['id']}", headers=headers)
    assert deleted.status_code == 204
    assert (await api.client.get(f"{USERS}/{created['id']}", headers=headers)).status_code == 404


async def test_super_admin_lists_a_named_tenant(api: Harness) -> None:
    headers = await _auth(api, Role.SUPER_ADMIN, None, "sa@platform.io")
    await api.users.add(make_user(Role.TENANT_ADMIN, TENANT_A, "member@a.io", PASSWORD))

    without = await api.client.get(USERS, headers=headers)
    with_tenant = await api.client.get(USERS, params={"tenant_id": str(TENANT_A)}, headers=headers)

    assert without.status_code == 400  # must name a tenant
    assert {row["email"] for row in with_tenant.json()["data"]} == {"member@a.io"}
