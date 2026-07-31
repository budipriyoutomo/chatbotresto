"""E6-S1: /whatsapp-instances endpoints end to end — envelope, RBAC, scope 404, secret hiding."""

from __future__ import annotations

import uuid

from app.domain.entities.outlet import Outlet
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.UUID("11111111-1111-1111-1111-111111111111")
TENANT_B = uuid.UUID("22222222-2222-2222-2222-222222222222")


async def _ta(api: Harness, tenant_id: uuid.UUID = TENANT_A) -> dict[str, str]:
    ta = make_user(Role.TENANT_ADMIN, tenant_id, f"ta-{tenant_id}@resto.io", "supersecret12")
    await api.users.add(ta)
    return api.auth(ta)


async def _outlet(api: Harness, tenant_id: uuid.UUID = TENANT_A) -> Outlet:
    outlet = Outlet(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        brand_id=uuid.uuid4(),
        name="Sudirman",
        slug=f"sudirman-{uuid.uuid4().hex[:6]}",
    )
    return await api.outlets.add(outlet)


async def test_unauthenticated_request_is_401(api: Harness) -> None:
    resp = await api.client.get("/api/v1/whatsapp-instances")
    assert resp.status_code == 401


async def test_register_instance_never_returns_token_or_secret(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)

    resp = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "+62 812-3456-7890"},
        headers=headers,
    )

    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["phone_number"] == "6281234567890"
    assert data["status"] == "disconnected"
    assert data["outlet_id"] == str(outlet.id)
    # 07 §5: wuzapi_token and webhook_secret are never exposed.
    assert "wuzapi_token" not in data
    assert "webhook_secret" not in data


async def test_register_with_invalid_phone_is_400(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)
    resp = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "0812"},
        headers=headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_second_instance_for_same_outlet_is_409(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)
    body = {"outlet_id": str(outlet.id), "phone_number": "6281234567890"}
    assert (
        await api.client.post("/api/v1/whatsapp-instances", json=body, headers=headers)
    ).status_code == 201

    resp = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6289999999999"},
        headers=headers,
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "RESOURCE_CONFLICT"


async def test_outlet_of_another_tenant_is_404(api: Harness) -> None:
    headers = await _ta(api)
    foreign = await _outlet(api, TENANT_B)
    resp = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(foreign.id), "phone_number": "6281234567890"},
        headers=headers,
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


async def test_pair_returns_qr_and_status_endpoint_reports_it(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)
    created = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6281234567890"},
        headers=headers,
    )
    instance_id = created.json()["data"]["id"]

    paired = await api.client.post(
        f"/api/v1/whatsapp-instances/{instance_id}/pair", headers=headers
    )
    assert paired.status_code == 200
    assert paired.json()["data"]["qr_code"] == "QR=="

    api.wa_gateway.status = "connected"
    status = await api.client.get(
        f"/api/v1/whatsapp-instances/{instance_id}/status", headers=headers
    )
    assert status.status_code == 200
    assert status.json()["data"]["status"] == "connected"


async def test_instance_of_another_tenant_is_404(api: Harness) -> None:
    headers_a = await _ta(api)
    outlet = await _outlet(api)
    created = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6281234567890"},
        headers=headers_a,
    )
    instance_id = created.json()["data"]["id"]

    headers_b = await _ta(api, TENANT_B)
    resp = await api.client.get(
        f"/api/v1/whatsapp-instances/{instance_id}/status", headers=headers_b
    )
    assert resp.status_code == 404


async def test_list_is_scoped_and_paginated(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)
    await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6281234567890"},
        headers=headers,
    )

    resp = await api.client.get("/api/v1/whatsapp-instances", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 1}

    other = await api.client.get("/api/v1/whatsapp-instances", headers=await _ta(api, TENANT_B))
    assert other.json()["meta"]["total"] == 0


async def test_delete_instance_is_204(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)
    created = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6281234567890"},
        headers=headers,
    )
    instance_id = created.json()["data"]["id"]

    resp = await api.client.delete(f"/api/v1/whatsapp-instances/{instance_id}", headers=headers)
    assert resp.status_code == 204

    gone = await api.client.get(f"/api/v1/whatsapp-instances/{instance_id}/status", headers=headers)
    assert gone.status_code == 404


async def test_outlet_manager_cannot_register_403(api: Harness) -> None:
    om = make_user(Role.OUTLET_MANAGER, TENANT_A, "om@resto.io", "supersecret12")
    await api.users.add(om)
    outlet = await _outlet(api)
    resp = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6281234567890"},
        headers=api.auth(om),
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_gateway_down_on_register_is_503(api: Harness) -> None:
    headers = await _ta(api)
    outlet = await _outlet(api)
    api.wa_gateway.fail = True
    resp = await api.client.post(
        "/api/v1/whatsapp-instances",
        json={"outlet_id": str(outlet.id), "phone_number": "6281234567890"},
        headers=headers,
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "WHATSAPP_GATEWAY_UNAVAILABLE"
