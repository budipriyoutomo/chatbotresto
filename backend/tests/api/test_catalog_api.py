"""E3-S1/S2/S3: menu/FAQ/promotion endpoints end to end — envelope, RBAC, scope 404."""

from __future__ import annotations

import uuid

from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()


async def _ta(
    api: Harness, tenant_id: uuid.UUID = TENANT_A, email: str = "ta@a.io"
) -> dict[str, str]:
    user = make_user(Role.TENANT_ADMIN, tenant_id, email, "tenantpass12")
    await api.users.add(user)
    return api.auth(user)


async def _brand(api: Harness, tenant_id: uuid.UUID = TENANT_A, slug: str = "kopi-kita") -> Brand:
    brand = Brand(id=uuid.uuid4(), tenant_id=tenant_id, name=slug, slug=slug)
    return await api.brands.add(brand)


async def _outlet(api: Harness, brand: Brand, slug: str = "sudirman") -> Outlet:
    outlet = Outlet(
        id=uuid.uuid4(),
        tenant_id=brand.tenant_id,
        brand_id=brand.id,
        name=slug,
        slug=slug,
    )
    return await api.outlets.add(outlet)


async def _create_menu(
    api: Harness, headers: dict[str, str], brand: Brand, **overrides: object
) -> dict[str, object]:
    payload: dict[str, object] = {
        "brand_id": str(brand.id),
        "name": "Es Kopi Susu",
        "price": "24000",
        "category": "Minuman",
    }
    payload.update(overrides)
    resp = await api.client.post("/api/v1/menus", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    data: dict[str, object] = resp.json()["data"]
    return data


class TestMenusApi:
    async def test_unauthenticated_request_is_401(self, api: Harness) -> None:
        assert (await api.client.get("/api/v1/menus")).status_code == 401

    async def test_create_and_read_brand_level_item(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)

        created = await _create_menu(api, headers, brand)
        assert created["outlet_id"] is None
        assert created["price"] == "24000.00"
        assert created["currency"] == "IDR"

        fetched = await api.client.get(f"/api/v1/menus/{created['id']}", headers=headers)
        assert fetched.status_code == 200
        assert fetched.json()["meta"] == {}

    async def test_create_outlet_override(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)
        outlet = await _outlet(api, brand)

        created = await _create_menu(api, headers, brand, outlet_id=str(outlet.id), price="26000")

        assert created["outlet_id"] == str(outlet.id)

    async def test_outlet_of_another_brand_is_400(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)
        other = await _brand(api, slug="teh-kita")
        foreign_outlet = await _outlet(api, other, slug="thamrin")

        resp = await api.client.post(
            "/api/v1/menus",
            json={
                "brand_id": str(brand.id),
                "outlet_id": str(foreign_outlet.id),
                "name": "X",
                "price": "1000",
            },
            headers=headers,
        )

        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"

    async def test_brand_of_another_tenant_is_404(self, api: Harness) -> None:
        headers = await _ta(api)
        foreign_brand = await _brand(api, TENANT_B, slug="lain")

        resp = await api.client.post(
            "/api/v1/menus",
            json={"brand_id": str(foreign_brand.id), "name": "X", "price": "1000"},
            headers=headers,
        )

        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

    async def test_negative_price_is_400(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)

        resp = await api.client.post(
            "/api/v1/menus",
            json={"brand_id": str(brand.id), "name": "X", "price": "-1"},
            headers=headers,
        )

        assert resp.status_code == 400

    async def test_missing_price_is_422(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)

        resp = await api.client.post(
            "/api/v1/menus", json={"brand_id": str(brand.id), "name": "X"}, headers=headers
        )

        assert resp.status_code == 422

    async def test_brand_manager_without_that_brand_assigned_is_404(self, api: Harness) -> None:
        """E3-S4: perannya boleh menulis baris brand, tapi brand ini bukan miliknya."""
        ta_headers = await _ta(api)
        brand = await _brand(api)
        await _create_menu(api, ta_headers, brand)

        bm = make_user(Role.BRAND_MANAGER, TENANT_A, "bm@a.io", "brandpass1234")
        await api.users.add(bm)
        bm_headers = api.auth(bm)

        write = await api.client.post(
            "/api/v1/menus",
            json={"brand_id": str(brand.id), "name": "X", "price": "1000"},
            headers=bm_headers,
        )
        read = await api.client.get("/api/v1/menus", headers=bm_headers)

        assert write.status_code == 404
        assert write.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
        assert read.status_code == 200
        assert read.json()["meta"]["total"] == 1

    async def test_brand_manager_writes_inside_their_own_brand(self, api: Harness) -> None:
        """E3-S4 / 15 §2: BM memegang katalog brand yang di-assign kepadanya."""
        await _ta(api)
        brand = await _brand(api)

        bm = make_user(Role.BRAND_MANAGER, TENANT_A, "bm2@a.io", "brandpass1234")
        await api.users.add(bm)
        api.users.brand_assignments[bm.id] = {brand.id}
        bm_headers = api.auth(bm)

        write = await api.client.post(
            "/api/v1/menus",
            json={"brand_id": str(brand.id), "name": "Kopi Brand", "price": "1000"},
            headers=bm_headers,
        )

        assert write.status_code == 201, write.text

    async def test_outlet_manager_writes_only_their_own_outlet_row(self, api: Harness) -> None:
        """E3-S4: OM boleh katalog lokal outlet-nya, tapi bukan baris brand."""
        await _ta(api)
        brand = await _brand(api)
        outlet = await _outlet(api, brand)

        om = make_user(Role.OUTLET_MANAGER, TENANT_A, "om@a.io", "outletpass1234")
        await api.users.add(om)
        api.users.outlet_assignments[om.id] = {outlet.id}
        om_headers = api.auth(om)

        local = await api.client.post(
            "/api/v1/menus",
            json={
                "brand_id": str(brand.id),
                "outlet_id": str(outlet.id),
                "name": "Kopi Lokal",
                "price": "1000",
            },
            headers=om_headers,
        )
        brand_level = await api.client.post(
            "/api/v1/menus",
            json={"brand_id": str(brand.id), "name": "Kopi Brand", "price": "1000"},
            headers=om_headers,
        )

        assert local.status_code == 201, local.text
        assert brand_level.status_code == 403
        assert brand_level.json()["error"]["code"] == "PERMISSION_DENIED"

    async def test_list_filters_and_pagination_meta(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)
        await _create_menu(api, headers, brand)
        await _create_menu(api, headers, brand, name="Nasi Goreng", category="Makanan")

        listed = await api.client.get(
            "/api/v1/menus", params={"category": "Makanan", "per_page": 5}, headers=headers
        )

        body = listed.json()
        assert body["meta"] == {"page": 1, "per_page": 5, "total": 1}
        assert [i["name"] for i in body["data"]] == ["Nasi Goreng"]

    async def test_menu_of_another_tenant_is_404(self, api: Harness) -> None:
        other_headers = await _ta(api, TENANT_B, "ta@b.io")
        foreign_brand = await _brand(api, TENANT_B, slug="lain")
        foreign = await _create_menu(api, other_headers, foreign_brand)

        headers = await _ta(api)
        resp = await api.client.get(f"/api/v1/menus/{foreign['id']}", headers=headers)

        assert resp.status_code == 404

    async def test_patch_and_soft_delete(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)
        created = await _create_menu(api, headers, brand)

        patched = await api.client.patch(
            f"/api/v1/menus/{created['id']}",
            json={"price": "26000", "is_available": False},
            headers=headers,
        )
        assert patched.status_code == 200
        assert patched.json()["data"]["price"] == "26000.00"
        assert patched.json()["data"]["is_available"] is False

        deleted = await api.client.delete(f"/api/v1/menus/{created['id']}", headers=headers)
        assert deleted.status_code == 204
        gone = await api.client.get(f"/api/v1/menus/{created['id']}", headers=headers)
        assert gone.status_code == 404

    async def test_sa_must_pass_tenant_id_to_list(self, api: Harness) -> None:
        sa = make_user(Role.SUPER_ADMIN, None, "sa@platform.io", "platformpass12")
        await api.users.add(sa)
        headers = api.auth(sa)

        resp = await api.client.get("/api/v1/menus", headers=headers)

        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


class TestFaqsApi:
    async def test_crud_and_active_filter(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)

        created = await api.client.post(
            "/api/v1/faqs",
            json={
                "brand_id": str(brand.id),
                "question": "Apakah ada parkir?",
                "answer": "Ada, gratis.",
                "sort_order": 1,
            },
            headers=headers,
        )
        assert created.status_code == 201
        faq_id = created.json()["data"]["id"]

        await api.client.post(
            "/api/v1/faqs",
            json={
                "brand_id": str(brand.id),
                "question": "Buka jam berapa?",
                "answer": "10.00-22.00",
                "is_active": False,
                "sort_order": 2,
            },
            headers=headers,
        )

        active = await api.client.get("/api/v1/faqs", params={"is_active": "true"}, headers=headers)
        assert [f["question"] for f in active.json()["data"]] == ["Apakah ada parkir?"]

        patched = await api.client.patch(
            f"/api/v1/faqs/{faq_id}", json={"answer": "Parkir motor saja."}, headers=headers
        )
        assert patched.json()["data"]["answer"] == "Parkir motor saja."

        assert (
            await api.client.delete(f"/api/v1/faqs/{faq_id}", headers=headers)
        ).status_code == 204

    async def test_scope_violation_is_404(self, api: Harness) -> None:
        other_headers = await _ta(api, TENANT_B, "ta@b.io")
        foreign_brand = await _brand(api, TENANT_B, slug="lain")
        created = await api.client.post(
            "/api/v1/faqs",
            json={"brand_id": str(foreign_brand.id), "question": "q", "answer": "a"},
            headers=other_headers,
        )

        headers = await _ta(api)
        resp = await api.client.get(f"/api/v1/faqs/{created.json()['data']['id']}", headers=headers)

        assert resp.status_code == 404


class TestPromotionsApi:
    async def test_create_list_active_and_window_validation(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)

        running = await api.client.post(
            "/api/v1/promotions",
            json={
                "brand_id": str(brand.id),
                "title": "Diskon Jumat",
                "description": "Diskon 20%",
                "starts_at": "2026-07-01T00:00:00+07:00",
                "ends_at": "2026-08-01T00:00:00+07:00",
            },
            headers=headers,
        )
        assert running.status_code == 201

        await api.client.post(
            "/api/v1/promotions",
            json={
                "brand_id": str(brand.id),
                "title": "Sudah lewat",
                "description": "Promo lama",
                "starts_at": "2026-01-01T00:00:00+07:00",
                "ends_at": "2026-02-01T00:00:00+07:00",
            },
            headers=headers,
        )

        active = await api.client.get(
            "/api/v1/promotions", params={"active": "true"}, headers=headers
        )
        assert [p["title"] for p in active.json()["data"]] == ["Diskon Jumat"]
        assert active.json()["meta"]["total"] == 1

        inverted = await api.client.post(
            "/api/v1/promotions",
            json={
                "brand_id": str(brand.id),
                "title": "Salah",
                "description": "x",
                "starts_at": "2026-08-01T00:00:00+07:00",
                "ends_at": "2026-07-01T00:00:00+07:00",
            },
            headers=headers,
        )
        assert inverted.status_code == 400
        assert inverted.json()["error"]["code"] == "VALIDATION_ERROR"

    async def test_patch_and_delete(self, api: Harness) -> None:
        headers = await _ta(api)
        brand = await _brand(api)
        created = await api.client.post(
            "/api/v1/promotions",
            json={
                "brand_id": str(brand.id),
                "title": "Diskon Jumat",
                "description": "Diskon 20%",
                "starts_at": "2026-07-01T00:00:00+07:00",
            },
            headers=headers,
        )
        promo_id = created.json()["data"]["id"]

        patched = await api.client.patch(
            f"/api/v1/promotions/{promo_id}", json={"is_active": False}, headers=headers
        )
        assert patched.json()["data"]["is_active"] is False

        assert (
            await api.client.delete(f"/api/v1/promotions/{promo_id}", headers=headers)
        ).status_code == 204
