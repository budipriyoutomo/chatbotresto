"""Sprint 4 (11 §5): sapuan isolasi multi-tenant menyeluruh di seluruh permukaan API.

Test isolasi per-repository dan per-endpoint sudah tersebar di berkas lain. Yang belum ada
adalah **sapuan tabel**: satu tempat yang menyebut *setiap* resource ber-scope tenant, sehingga
resource baru yang lupa difilter akan jatuh di sini alih-alih lolos karena tidak ada yang
memikirkan untuk menulis testnya.

Dua properti yang dijaga (07 §1, 14 §2):

1. **Akses langsung ke id milik tenant lain → 404**, bukan 403 dan bukan 200. 403 sudah
   membocorkan bahwa id itu ada.
2. **Endpoint list tidak pernah membocorkan baris tenant lain**, meskipun idnya tidak ditebak.

Tenant A memegang seluruh data; TA milik tenant B yang mengetuk. Semua fixture dibuat langsung
lewat repository (bukan lewat API) supaya sapuan ini menguji pembacaan, bukan penulisan.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.domain.entities.brand import Brand
from app.domain.entities.faq import Faq
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.outlet import Outlet
from app.domain.entities.promotion import Promotion
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.value_objects.money import Money
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()

API = "/api/v1"


class Fixtures:
    """Everything tenant A owns, keyed by the resource name used in the sweep tables."""

    def __init__(self, **ids: uuid.UUID) -> None:
        self.ids = ids

    def __getitem__(self, name: str) -> uuid.UUID:
        return self.ids[name]


async def _seed_tenant_a(api: Harness) -> Fixtures:
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="Kopi A", slug="kopi-a")
    )
    outlet = await api.outlets.add(
        Outlet(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            brand_id=brand.id,
            name="Sudirman",
            slug="sudirman-a",
        )
    )
    menu = await api.menus.add(
        MenuItem(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            brand_id=brand.id,
            outlet_id=None,
            name="Es Kopi Rahasia",
            price=Money(Decimal("24000.00")),
        )
    )
    faq = await api.faqs.add(
        Faq(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            brand_id=brand.id,
            outlet_id=None,
            question="Rahasia A?",
            answer="Hanya untuk tenant A.",
        )
    )
    promo = await api.promotions.add(
        Promotion(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            brand_id=brand.id,
            outlet_id=None,
            title="Promo Rahasia A",
            description="Hanya tenant A",
            starts_at=datetime(2026, 1, 1, tzinfo=UTC),
            ends_at=datetime(2027, 1, 1, tzinfo=UTC),
        )
    )
    instance = await api.wa_instances.add(
        WhatsappInstance(
            id=uuid.uuid4(),
            tenant_id=TENANT_A,
            outlet_id=outlet.id,
            phone_number="6280000000001",
            wuzapi_instance_id="wz-a",
            wuzapi_token="tok-a",  # noqa: S106 - fixture value, not a credential
            webhook_secret="whsec-a",  # noqa: S106 - fixture value, not a credential
        )
    )
    return Fixtures(
        tenant=TENANT_A,
        brand=brand.id,
        outlet=outlet.id,
        menu=menu.id,
        faq=faq.id,
        promotion=promo.id,
        instance=instance.id,
    )


async def _intruder(api: Harness) -> dict[str, str]:
    """A fully legitimate tenant admin — of the wrong tenant."""
    user = make_user(Role.TENANT_ADMIN, TENANT_B, "ta@b.io", "tenantpass12")
    await api.users.add(user)
    return api.auth(user)


# (resource key, url template). Every tenant-scoped resource with an id-addressable route.
READABLE: list[tuple[str, str]] = [
    ("tenant", f"{API}/tenants/{{id}}"),
    ("brand", f"{API}/brands/{{id}}"),
    ("outlet", f"{API}/outlets/{{id}}"),
    ("menu", f"{API}/menus/{{id}}"),
    ("faq", f"{API}/faqs/{{id}}"),
    ("promotion", f"{API}/promotions/{{id}}"),
]

WRITABLE: list[tuple[str, str, dict[str, Any]]] = [
    ("brand", f"{API}/brands/{{id}}", {"name": "dibajak"}),
    ("outlet", f"{API}/outlets/{{id}}", {"name": "dibajak"}),
    ("menu", f"{API}/menus/{{id}}", {"name": "dibajak"}),
    ("faq", f"{API}/faqs/{{id}}", {"answer": "dibajak"}),
    ("promotion", f"{API}/promotions/{{id}}", {"description": "dibajak"}),
]

DELETABLE: list[tuple[str, str]] = [
    ("brand", f"{API}/brands/{{id}}"),
    ("outlet", f"{API}/outlets/{{id}}"),
    ("menu", f"{API}/menus/{{id}}"),
    ("faq", f"{API}/faqs/{{id}}"),
    ("promotion", f"{API}/promotions/{{id}}"),
    ("instance", f"{API}/whatsapp-instances/{{id}}"),
]

LISTABLE: list[tuple[str, str]] = [
    ("brand", f"{API}/brands"),
    ("outlet", f"{API}/outlets"),
    ("menu", f"{API}/menus"),
    ("faq", f"{API}/faqs"),
    ("promotion", f"{API}/promotions"),
    ("instance", f"{API}/whatsapp-instances"),
]


class TestForeignIdsAreInvisible:
    @pytest.mark.parametrize(("resource", "template"), READABLE, ids=[r for r, _ in READABLE])
    async def test_reading_another_tenants_resource_is_404(
        self, api: Harness, resource: str, template: str
    ) -> None:
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.get(template.format(id=seeded[resource]), headers=headers)

        assert response.status_code == 404, f"{resource}: {response.text}"
        assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

    @pytest.mark.parametrize(
        ("resource", "template", "patch"), WRITABLE, ids=[r for r, _, _ in WRITABLE]
    )
    async def test_updating_another_tenants_resource_is_404(
        self, api: Harness, resource: str, template: str, patch: dict[str, Any]
    ) -> None:
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.patch(
            template.format(id=seeded[resource]), json=patch, headers=headers
        )

        assert response.status_code == 404, f"{resource}: {response.text}"

    @pytest.mark.parametrize(("resource", "template"), DELETABLE, ids=[r for r, _ in DELETABLE])
    async def test_deleting_another_tenants_resource_is_404(
        self, api: Harness, resource: str, template: str
    ) -> None:
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.delete(template.format(id=seeded[resource]), headers=headers)

        assert response.status_code == 404, f"{resource}: {response.text}"

    async def test_pairing_another_tenants_whatsapp_number_is_404(self, api: Harness) -> None:
        """The most sensitive row in the system (AGENTS §7 #3): the phone→tenant mapping."""
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        paired = await api.client.post(
            f"{API}/whatsapp-instances/{seeded['instance']}/pair", headers=headers
        )
        status = await api.client.get(
            f"{API}/whatsapp-instances/{seeded['instance']}/status", headers=headers
        )

        assert paired.status_code == 404
        assert status.status_code == 404


class TestListsNeverLeak:
    @pytest.mark.parametrize(("resource", "url"), LISTABLE, ids=[r for r, _ in LISTABLE])
    async def test_a_list_shows_nothing_of_another_tenant(
        self, api: Harness, resource: str, url: str
    ) -> None:
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.get(url, headers=headers)

        assert response.status_code == 200, f"{resource}: {response.text}"
        returned = {row["id"] for row in response.json()["data"]}
        assert str(seeded[resource]) not in returned
        assert returned == set()  # tenant B owns nothing at all

    async def test_a_filtered_list_cannot_be_aimed_at_another_tenants_parent(
        self, api: Harness
    ) -> None:
        """Passing a foreign brand_id must not turn a list into a cross-tenant read."""
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.get(
            f"{API}/menus", params={"brand_id": str(seeded["brand"])}, headers=headers
        )

        assert response.status_code in (200, 404)
        if response.status_code == 200:
            assert response.json()["data"] == []

    async def test_search_cannot_be_used_to_confirm_another_tenants_data(
        self, api: Harness
    ) -> None:
        await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.get(
            f"{API}/menus", params={"q": "Es Kopi Rahasia"}, headers=headers
        )

        assert response.status_code == 200
        assert response.json()["data"] == []
        assert "Rahasia" not in response.text


class TestCreationCannotReachAcrossTenants:
    async def test_a_child_cannot_be_attached_to_another_tenants_brand(self, api: Harness) -> None:
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        for path, payload in (
            (f"{API}/menus", {"brand_id": str(seeded["brand"]), "name": "X", "price": "1000"}),
            (f"{API}/faqs", {"brand_id": str(seeded["brand"]), "question": "X", "answer": "Y"}),
            (f"{API}/outlets", {"brand_id": str(seeded["brand"]), "name": "X", "slug": "x-b"}),
        ):
            response = await api.client.post(path, json=payload, headers=headers)
            assert response.status_code == 404, f"{path}: {response.text}"

    async def test_a_whatsapp_number_cannot_be_bound_to_another_tenants_outlet(
        self, api: Harness
    ) -> None:
        seeded = await _seed_tenant_a(api)
        headers = await _intruder(api)

        response = await api.client.post(
            f"{API}/whatsapp-instances",
            json={"outlet_id": str(seeded["outlet"]), "phone_number": "6289999999999"},
            headers=headers,
        )

        assert response.status_code == 404
