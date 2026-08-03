"""E4-S2: /conversations end to end — read-only, urut last_message_at, scope per assignment."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.domain.entities.brand import Brand
from app.domain.entities.conversation import Conversation
from app.domain.entities.message import Message
from app.domain.entities.outlet import Outlet
from app.domain.value_objects.message_direction import MessageDirection
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()
CONV = "/api/v1/conversations"
PASSWORD = "kata-sandi-panjang"


async def _outlet(api: Harness, tenant_id: uuid.UUID, slug: str) -> Outlet:
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=tenant_id, name=slug, slug=f"brand-{slug}")
    )
    return await api.outlets.add(
        Outlet(id=uuid.uuid4(), tenant_id=tenant_id, brand_id=brand.id, name=slug, slug=slug)
    )


async def _thread(
    api: Harness, outlet: Outlet, phone: str, when: datetime, name: str | None = None
) -> Conversation:
    return await api.conversations.add(
        Conversation(
            id=uuid.uuid4(),
            tenant_id=outlet.tenant_id,
            outlet_id=outlet.id,
            customer_phone=phone,
            customer_name=name,
            last_message_at=when,
        )
    )


async def _ta(api: Harness, email: str = "ta@a.io") -> dict[str, str]:
    user = make_user(Role.TENANT_ADMIN, TENANT_A, email, PASSWORD)
    await api.users.add(user)
    return api.auth(user)


async def test_unauthenticated_request_is_401(api: Harness) -> None:
    assert (await api.client.get(CONV)).status_code == 401


async def test_threads_come_back_most_recently_active_first(api: Harness) -> None:
    """07 §6: sort last_message_at desc — apa yang operator butuh lihat lebih dulu."""
    headers = await _ta(api)
    outlet = await _outlet(api, TENANT_A, "sudirman")
    await _thread(api, outlet, "628111", datetime(2026, 7, 20, tzinfo=UTC))
    await _thread(api, outlet, "628333", datetime(2026, 7, 24, tzinfo=UTC))
    await _thread(api, outlet, "628222", datetime(2026, 7, 22, tzinfo=UTC))

    resp = await api.client.get(CONV, headers=headers)

    assert resp.status_code == 200
    assert [c["customer_phone"] for c in resp.json()["data"]] == ["628333", "628222", "628111"]
    assert resp.json()["meta"]["total"] == 3


async def test_threads_of_another_tenant_are_invisible(api: Harness) -> None:
    headers = await _ta(api, "ta2@a.io")
    foreign = await _outlet(api, TENANT_B, "thamrin")
    theirs = await _thread(api, foreign, "628999", datetime(2026, 7, 24, tzinfo=UTC))

    listed = await api.client.get(CONV, headers=headers)
    fetched = await api.client.get(f"{CONV}/{theirs.id}", headers=headers)

    assert listed.json()["data"] == []
    assert fetched.status_code == 404


async def test_filter_by_outlet_and_search_by_customer(api: Harness) -> None:
    headers = await _ta(api, "ta3@a.io")
    one = await _outlet(api, TENANT_A, "sudirman")
    two = await _outlet(api, TENANT_A, "thamrin")
    await _thread(api, one, "628111", datetime(2026, 7, 20, tzinfo=UTC), name="Andi")
    await _thread(api, two, "628222", datetime(2026, 7, 21, tzinfo=UTC), name="Budi")

    by_outlet = await api.client.get(CONV, params={"outlet_id": str(one.id)}, headers=headers)
    by_name = await api.client.get(CONV, params={"q": "Budi"}, headers=headers)

    assert [c["customer_phone"] for c in by_outlet.json()["data"]] == ["628111"]
    assert [c["customer_phone"] for c in by_name.json()["data"]] == ["628222"]


async def test_messages_of_a_thread_are_paged_oldest_first(api: Harness) -> None:
    headers = await _ta(api, "ta4@a.io")
    outlet = await _outlet(api, TENANT_A, "sudirman")
    thread = await _thread(api, outlet, "628111", datetime(2026, 7, 20, tzinfo=UTC))
    for i in range(3):
        await api.messages.add(
            Message(
                id=uuid.uuid4(),
                conversation_id=thread.id,
                tenant_id=TENANT_A,
                direction=MessageDirection.INBOUND,
                content=f"pesan {i}",
                created_at=datetime(2026, 7, 20, 10, i, tzinfo=UTC),
            )
        )

    resp = await api.client.get(f"{CONV}/{thread.id}/messages", headers=headers)

    assert [m["content"] for m in resp.json()["data"]] == ["pesan 0", "pesan 1", "pesan 2"]
    assert resp.json()["meta"]["total"] == 3


async def test_messages_of_another_tenants_thread_are_404(api: Harness) -> None:
    headers = await _ta(api, "ta5@a.io")
    foreign = await _outlet(api, TENANT_B, "thamrin")
    theirs = await _thread(api, foreign, "628999", datetime(2026, 7, 24, tzinfo=UTC))

    resp = await api.client.get(f"{CONV}/{theirs.id}/messages", headers=headers)

    assert resp.status_code == 404


async def test_an_outlet_manager_sees_only_their_own_outlets_threads(api: Harness) -> None:
    """15 §2: R* — assignment yang menentukan, bukan tenant saja."""
    mine = await _outlet(api, TENANT_A, "sudirman")
    other = await _outlet(api, TENANT_A, "thamrin")
    ours = await _thread(api, mine, "628111", datetime(2026, 7, 20, tzinfo=UTC))
    theirs = await _thread(api, other, "628222", datetime(2026, 7, 21, tzinfo=UTC))

    om = make_user(Role.OUTLET_MANAGER, TENANT_A, "om@a.io", PASSWORD)
    await api.users.add(om)
    api.users.outlet_assignments[om.id] = {mine.id}
    headers = api.auth(om)

    listed = await api.client.get(CONV, headers=headers)
    own = await api.client.get(f"{CONV}/{ours.id}", headers=headers)
    foreign = await api.client.get(f"{CONV}/{theirs.id}", headers=headers)

    assert [c["customer_phone"] for c in listed.json()["data"]] == ["628111"]
    assert own.status_code == 200
    assert foreign.status_code == 404  # same tenant, outside the assignment


async def test_a_brand_manager_sees_the_threads_of_their_brands_outlets(api: Harness) -> None:
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="Kopi", slug="kopi")
    )
    outlet = await api.outlets.add(
        Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s-bm")
    )
    other = await _outlet(api, TENANT_A, "lain")
    await _thread(api, outlet, "628111", datetime(2026, 7, 20, tzinfo=UTC))
    await _thread(api, other, "628222", datetime(2026, 7, 21, tzinfo=UTC))

    bm = make_user(Role.BRAND_MANAGER, TENANT_A, "bm@a.io", PASSWORD)
    await api.users.add(bm)
    api.users.brand_assignments[bm.id] = {brand.id}
    headers = api.auth(bm)

    listed = await api.client.get(CONV, headers=headers)

    assert [c["customer_phone"] for c in listed.json()["data"]] == ["628111"]


async def test_conversations_are_read_only(api: Harness) -> None:
    """02-PRD F13: membalas manual belum ada — tidak boleh ada jalan tulis di sini."""
    headers = await _ta(api, "ta6@a.io")
    outlet = await _outlet(api, TENANT_A, "sudirman")
    thread = await _thread(api, outlet, "628111", datetime(2026, 7, 20, tzinfo=UTC))

    for method, url in (
        ("POST", CONV),
        ("PATCH", f"{CONV}/{thread.id}"),
        ("DELETE", f"{CONV}/{thread.id}"),
        ("POST", f"{CONV}/{thread.id}/messages"),
    ):
        resp = await api.client.request(method, url, json={}, headers=headers)
        assert resp.status_code == 405, f"{method} {url} → {resp.status_code}"
