"""E2-S1/S2/S3: tenant/brand/outlet endpoints end to end — envelope, RBAC, scope 404."""

from __future__ import annotations

import uuid

from app.domain.entities.tenant import Tenant
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user


async def _sa(api: Harness) -> dict[str, str]:
    sa = make_user(Role.SUPER_ADMIN, None, "sa@platform.io", "platformpass12")
    await api.users.add(sa)
    return api.auth(sa)


async def test_unauthenticated_request_is_401(api: Harness) -> None:
    resp = await api.client.get("/api/v1/tenants")
    assert resp.status_code == 401


async def test_sa_creates_and_reads_tenant(api: Harness) -> None:
    headers = await _sa(api)

    created = await api.client.post(
        "/api/v1/tenants", json={"name": "Grup Resto", "slug": "grup-resto"}, headers=headers
    )
    assert created.status_code == 201
    body = created.json()
    assert body["data"]["slug"] == "grup-resto"
    assert body["meta"] == {}
    tenant_id = body["data"]["id"]

    fetched = await api.client.get(f"/api/v1/tenants/{tenant_id}", headers=headers)
    assert fetched.status_code == 200


async def test_create_tenant_invalid_slug_is_400(api: Harness) -> None:
    headers = await _sa(api)
    resp = await api.client.post(
        "/api/v1/tenants", json={"name": "Bad", "slug": "Bad Slug"}, headers=headers
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_create_tenant_missing_name_is_422(api: Harness) -> None:
    headers = await _sa(api)
    resp = await api.client.post("/api/v1/tenants", json={"slug": "x"}, headers=headers)
    assert resp.status_code == 422


async def test_duplicate_tenant_slug_is_409(api: Harness) -> None:
    headers = await _sa(api)
    payload = {"name": "A", "slug": "dup"}
    assert (
        await api.client.post("/api/v1/tenants", json=payload, headers=headers)
    ).status_code == 201
    resp = await api.client.post("/api/v1/tenants", json=payload, headers=headers)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "RESOURCE_CONFLICT"


async def test_tenant_admin_cannot_create_tenant_403(api: Harness) -> None:
    ta = make_user(Role.TENANT_ADMIN, uuid.uuid4(), "ta@resto.io", "supersecret12")
    await api.users.add(ta)
    resp = await api.client.post(
        "/api/v1/tenants", json={"name": "X", "slug": "x"}, headers=api.auth(ta)
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_tenant_admin_reading_other_tenant_is_404(api: Harness) -> None:
    tenant_id = uuid.uuid4()
    ta = make_user(Role.TENANT_ADMIN, tenant_id, "ta@resto.io", "supersecret12")
    await api.users.add(ta)
    await api.tenants.add(Tenant(id=tenant_id, name="Own", slug="own"))

    resp = await api.client.get(f"/api/v1/tenants/{uuid.uuid4()}", headers=api.auth(ta))
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


async def test_full_org_flow_sa_creates_brand_and_outlet(api: Harness) -> None:
    headers = await _sa(api)
    tenant = await api.client.post(
        "/api/v1/tenants", json={"name": "Grup", "slug": "grup"}, headers=headers
    )
    tenant_id = tenant.json()["data"]["id"]

    brand = await api.client.post(
        "/api/v1/brands",
        json={"tenant_id": tenant_id, "name": "Kopi", "slug": "kopi"},
        headers=headers,
    )
    assert brand.status_code == 201
    brand_id = brand.json()["data"]["id"]

    outlet = await api.client.post(
        "/api/v1/outlets",
        json={
            "brand_id": brand_id,
            "name": "Sudirman",
            "slug": "sudirman",
            "opening_hours": {"mon": [{"open": "09:00", "close": "22:00"}]},
            "timezone": "Asia/Jakarta",
        },
        headers=headers,
    )
    assert outlet.status_code == 201
    assert outlet.json()["data"]["tenant_id"] == tenant_id

    listing = await api.client.get(f"/api/v1/outlets?tenant_id={tenant_id}", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["meta"]["total"] == 1


async def test_tenant_list_update_delete(api: Harness) -> None:
    headers = await _sa(api)
    created = await api.client.post(
        "/api/v1/tenants", json={"name": "Grup", "slug": "grup"}, headers=headers
    )
    tenant_id = created.json()["data"]["id"]

    listing = await api.client.get("/api/v1/tenants", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["meta"]["total"] == 1

    updated = await api.client.patch(
        f"/api/v1/tenants/{tenant_id}", json={"status": "suspended"}, headers=headers
    )
    assert updated.json()["data"]["status"] == "suspended"

    deleted = await api.client.delete(f"/api/v1/tenants/{tenant_id}", headers=headers)
    assert deleted.status_code == 204
    gone = await api.client.get(f"/api/v1/tenants/{tenant_id}", headers=headers)
    assert gone.status_code == 404


async def test_brand_crud_lifecycle(api: Harness) -> None:
    headers = await _sa(api)
    tenant = await api.client.post(
        "/api/v1/tenants", json={"name": "Grup", "slug": "grup"}, headers=headers
    )
    tenant_id = tenant.json()["data"]["id"]
    created = await api.client.post(
        "/api/v1/brands",
        json={"tenant_id": tenant_id, "name": "Kopi", "slug": "kopi"},
        headers=headers,
    )
    brand_id = created.json()["data"]["id"]

    got = await api.client.get(f"/api/v1/brands/{brand_id}", headers=headers)
    assert got.status_code == 200

    listing = await api.client.get(f"/api/v1/brands?tenant_id={tenant_id}", headers=headers)
    assert listing.json()["meta"]["total"] == 1

    updated = await api.client.patch(
        f"/api/v1/brands/{brand_id}", json={"name": "Kopi Baru"}, headers=headers
    )
    assert updated.json()["data"]["name"] == "Kopi Baru"

    deleted = await api.client.delete(f"/api/v1/brands/{brand_id}", headers=headers)
    assert deleted.status_code == 204
    assert (await api.client.get(f"/api/v1/brands/{brand_id}", headers=headers)).status_code == 404


async def test_outlet_crud_lifecycle(api: Harness) -> None:
    headers = await _sa(api)
    tenant = await api.client.post(
        "/api/v1/tenants", json={"name": "Grup", "slug": "grup"}, headers=headers
    )
    tenant_id = tenant.json()["data"]["id"]
    brand = await api.client.post(
        "/api/v1/brands",
        json={"tenant_id": tenant_id, "name": "Kopi", "slug": "kopi"},
        headers=headers,
    )
    brand_id = brand.json()["data"]["id"]
    created = await api.client.post(
        "/api/v1/outlets",
        json={"brand_id": brand_id, "name": "Sudirman", "slug": "sudirman"},
        headers=headers,
    )
    outlet_id = created.json()["data"]["id"]

    got = await api.client.get(f"/api/v1/outlets/{outlet_id}", headers=headers)
    assert got.status_code == 200

    updated = await api.client.patch(
        f"/api/v1/outlets/{outlet_id}",
        json={"opening_hours": {"tue": [{"open": "08:00", "close": "17:00"}]}},
        headers=headers,
    )
    assert updated.json()["data"]["opening_hours"] == {"tue": [{"open": "08:00", "close": "17:00"}]}

    deleted = await api.client.delete(f"/api/v1/outlets/{outlet_id}", headers=headers)
    assert deleted.status_code == 204


async def test_create_outlet_bad_timezone_is_400(api: Harness) -> None:
    headers = await _sa(api)
    tenant = await api.client.post(
        "/api/v1/tenants", json={"name": "Grup", "slug": "grup"}, headers=headers
    )
    tenant_id = tenant.json()["data"]["id"]
    brand = await api.client.post(
        "/api/v1/brands",
        json={"tenant_id": tenant_id, "name": "Kopi", "slug": "kopi"},
        headers=headers,
    )
    brand_id = brand.json()["data"]["id"]

    resp = await api.client.post(
        "/api/v1/outlets",
        json={"brand_id": brand_id, "name": "X", "slug": "x", "timezone": "Mars/Base"},
        headers=headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
