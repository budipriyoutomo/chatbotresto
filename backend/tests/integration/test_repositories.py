"""E1-S2: repository round-trips against real Postgres + multi-tenant isolation (11 §5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.brand import Brand
from app.domain.entities.conversation import Conversation
from app.domain.entities.message import Message
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.entities.user import User
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.value_objects.message_direction import MessageDirection
from app.domain.value_objects.role import Role
from app.domain.value_objects.whatsapp_status import WhatsappStatus
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.conversation_repository import (
    SqlAlchemyConversationRepository,
)
from app.infrastructure.db.repositories.message_repository import SqlAlchemyMessageRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository
from app.infrastructure.db.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.db.repositories.whatsapp_instance_repository import (
    SqlAlchemyWhatsappInstanceRepository,
)
from app.infrastructure.security.cipher import FernetCipher, generate_key


async def _make_tenant(session: AsyncSession, slug: str) -> Tenant:
    repo = SqlAlchemyTenantRepository(session)
    return await repo.add(Tenant(id=uuid.uuid4(), name=slug, slug=slug))


async def _make_outlet(session: AsyncSession, tenant: Tenant, slug: str) -> Outlet:
    brands = SqlAlchemyBrandRepository(session)
    brand = await brands.add(
        Brand(id=uuid.uuid4(), tenant_id=tenant.id, name=slug, slug=f"brand-{slug}")
    )
    outlets = SqlAlchemyOutletRepository(session)
    return await outlets.add(
        Outlet(id=uuid.uuid4(), tenant_id=tenant.id, brand_id=brand.id, name=slug, slug=slug)
    )


async def test_tenant_roundtrip_and_slug_lookup(db_session: AsyncSession) -> None:
    repo = SqlAlchemyTenantRepository(db_session)
    created = await repo.add(Tenant(id=uuid.uuid4(), name="Grup", slug="grup"))
    await db_session.flush()

    assert (await repo.get(created.id)) is not None
    assert (await repo.get_by_slug("grup")).id == created.id
    items, total = await repo.list(limit=10, offset=0)
    assert total == 1 and len(items) == 1


async def test_brand_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    tenant_a = await _make_tenant(db_session, "tenant-a")
    tenant_b = await _make_tenant(db_session, "tenant-b")
    brands = SqlAlchemyBrandRepository(db_session)
    brand = await brands.add(
        Brand(id=uuid.uuid4(), tenant_id=tenant_a.id, name="Kopi", slug="kopi")
    )

    # Tenant B's scope must not see tenant A's brand; SA's platform lookup still does.
    assert await brands.get(tenant_b.id, brand.id) is None
    assert await brands.get(tenant_a.id, brand.id) is not None
    assert await brands.get_by_id(brand.id) is not None

    items_b, total_b = await brands.list(tenant_b.id, limit=10, offset=0)
    assert total_b == 0 and items_b == []


async def test_outlet_roundtrip_and_brand_scoped_slug(db_session: AsyncSession) -> None:
    tenant = await _make_tenant(db_session, "tenant-o")
    brands = SqlAlchemyBrandRepository(db_session)
    brand = await brands.add(Brand(id=uuid.uuid4(), tenant_id=tenant.id, name="Kopi", slug="kopi"))
    outlets = SqlAlchemyOutletRepository(db_session)
    outlet = await outlets.add(
        Outlet(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            brand_id=brand.id,
            name="Sudirman",
            slug="sudirman",
            opening_hours={"mon": [{"open": "09:00", "close": "22:00"}]},
        )
    )

    assert (await outlets.get(tenant.id, outlet.id)) is not None
    assert (await outlets.get_by_slug(tenant.id, brand.id, "sudirman")).id == outlet.id
    items, total = await outlets.list(tenant.id, brand.id, limit=10, offset=0)
    assert total == 1


async def test_user_by_email_and_last_login(db_session: AsyncSession) -> None:
    tenant = await _make_tenant(db_session, "tenant-u")
    users = SqlAlchemyUserRepository(db_session)
    user = await users.add(
        User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            email="ta@resto.io",
            password_hash="hash",
            full_name="TA",
            role=Role.TENANT_ADMIN,
        )
    )

    fetched = await users.get_by_email("ta@resto.io")
    assert fetched is not None and fetched.id == user.id
    assert await users.brand_ids_for(user.id) == frozenset()


async def _make_instance(
    session: AsyncSession, tenant: Tenant, outlet: Outlet, phone: str
) -> tuple[SqlAlchemyWhatsappInstanceRepository, WhatsappInstance]:
    repo = SqlAlchemyWhatsappInstanceRepository(session, FernetCipher(generate_key()))
    instance = await repo.add(
        WhatsappInstance(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            outlet_id=outlet.id,
            phone_number=phone,
            wuzapi_instance_id=f"wz-{phone}",
            wuzapi_token="plaintext-token",
            webhook_secret="whsec",
        )
    )
    return repo, instance


async def test_whatsapp_token_is_encrypted_at_rest(db_session: AsyncSession) -> None:
    tenant = await _make_tenant(db_session, "tenant-w")
    outlet = await _make_outlet(db_session, tenant, "sudirman")
    repo, instance = await _make_instance(db_session, tenant, outlet, "6281111111111")

    # The entity carries plaintext, the column does not (03 §8).
    assert instance.wuzapi_token == "plaintext-token"
    stored = (
        await db_session.execute(
            text("SELECT wuzapi_token FROM whatsapp_instances WHERE id = :id"),
            {"id": instance.id},
        )
    ).scalar_one()
    assert stored != "plaintext-token"

    reread = await repo.get(tenant.id, instance.id)
    assert reread is not None and reread.wuzapi_token == "plaintext-token"


async def test_whatsapp_instance_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    tenant_a = await _make_tenant(db_session, "tenant-wa")
    tenant_b = await _make_tenant(db_session, "tenant-wb")
    outlet_a = await _make_outlet(db_session, tenant_a, "outlet-wa")
    repo, instance = await _make_instance(db_session, tenant_a, outlet_a, "6282222222222")

    assert await repo.get(tenant_b.id, instance.id) is None
    assert await repo.get(tenant_a.id, instance.id) is not None
    # SA's platform lookup and the uniqueness/resolver lookups stay deliberately unscoped.
    assert await repo.get_by_id(instance.id) is not None
    assert await repo.get_by_phone_number("6282222222222") is not None

    items_b, total_b = await repo.list(tenant_b.id, None, limit=10, offset=0)
    assert total_b == 0 and items_b == []

    # A cross-tenant delete must be a no-op, not a silent removal.
    await repo.delete(tenant_b.id, instance.id)
    assert await repo.get(tenant_a.id, instance.id) is not None


async def test_whatsapp_status_transition_is_persisted(db_session: AsyncSession) -> None:
    tenant = await _make_tenant(db_session, "tenant-ws")
    outlet = await _make_outlet(db_session, tenant, "outlet-ws")
    repo, instance = await _make_instance(db_session, tenant, outlet, "6283333333333")

    now = datetime(2026, 7, 23, 10, 0, tzinfo=UTC)
    instance.apply_status(WhatsappStatus.CONNECTED, now)
    updated = await repo.update(tenant.id, instance)

    assert updated.status is WhatsappStatus.CONNECTED
    assert updated.last_connected_at == now

    await repo.delete(tenant.id, instance.id)
    assert await repo.get_by_outlet(outlet.id) is None


async def test_conversation_find_or_create_and_message_idempotency(
    db_session: AsyncSession,
) -> None:
    tenant = await _make_tenant(db_session, "tenant-c")
    outlet = await _make_outlet(db_session, tenant, "outlet-c")
    conversations = SqlAlchemyConversationRepository(db_session)
    messages = SqlAlchemyMessageRepository(db_session)

    convo = await conversations.add(
        Conversation(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            outlet_id=outlet.id,
            customer_phone="6281234567890",
            customer_name="Andi",
            last_message_at=datetime(2026, 7, 23, 10, 0, tzinfo=UTC),
        )
    )
    found = await conversations.get_by_outlet_and_phone(tenant.id, outlet.id, "6281234567890")
    assert found is not None and found.id == convo.id

    # E5-S3: the thread's language survives a round-trip (the fallback reads it back, 08 §2).
    found.detected_language = "ja"
    await conversations.update(tenant.id, found)
    reloaded = await conversations.get(tenant.id, convo.id)
    assert reloaded is not None and reloaded.detected_language == "ja"

    assert await messages.exists_by_wa_message_id("wa-1") is False
    await messages.add(
        Message(
            id=uuid.uuid4(),
            conversation_id=convo.id,
            tenant_id=tenant.id,
            direction=MessageDirection.INBOUND,
            content="halo",
            wa_message_id="wa-1",
        )
    )
    assert await messages.exists_by_wa_message_id("wa-1") is True


async def test_conversation_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    tenant_a = await _make_tenant(db_session, "tenant-ca")
    tenant_b = await _make_tenant(db_session, "tenant-cb")
    outlet_a = await _make_outlet(db_session, tenant_a, "outlet-ca")
    conversations = SqlAlchemyConversationRepository(db_session)
    convo = await conversations.add(
        Conversation(
            id=uuid.uuid4(),
            tenant_id=tenant_a.id,
            outlet_id=outlet_a.id,
            customer_phone="6281234567890",
            last_message_at=datetime(2026, 7, 23, 10, 0, tzinfo=UTC),
        )
    )

    assert await conversations.get(tenant_b.id, convo.id) is None
    assert await conversations.get(tenant_a.id, convo.id) is not None
    assert (
        await conversations.get_by_outlet_and_phone(tenant_b.id, outlet_a.id, "6281234567890")
        is None
    )


async def test_outlet_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    """11 §5: setiap repository wajib punya bukti tenant A tak terbaca oleh scope tenant B."""
    tenant_a = await _make_tenant(db_session, "tenant-oa")
    tenant_b = await _make_tenant(db_session, "tenant-ob")
    outlet_a = await _make_outlet(db_session, tenant_a, "outlet-oa")
    outlets = SqlAlchemyOutletRepository(db_session)

    assert await outlets.get(tenant_b.id, outlet_a.id) is None
    assert await outlets.get(tenant_a.id, outlet_a.id) is not None

    items, total = await outlets.list(tenant_b.id, limit=10, offset=0)
    assert (items, total) == ([], 0)
    # The brand-scoped slug lookup must not become a cross-tenant read either.
    assert (await outlets.get_by_slug(tenant_b.id, outlet_a.brand_id, outlet_a.slug)) is None


async def test_user_lookup_carries_the_tenant_that_scopes_every_other_read(
    db_session: AsyncSession,
) -> None:
    """Identity is the documented exception to AGENTS §7 #1, and this pins why.

    ``UserRepository.get()`` takes no ``tenant_id`` on purpose: it is the lookup that **
    establishes** the tenant for the request, so it cannot be filtered by one — and a
    SUPER_ADMIN has ``tenant_id = None`` to filter by at all. The id it takes comes from a
    signed JWT, never from a URL. What must hold is that the row carries the tenant faithfully,
    because every later query is filtered by what this returns.
    """
    tenant_a = await _make_tenant(db_session, "tenant-ua")
    users = SqlAlchemyUserRepository(db_session)
    user_a = await users.add(
        User(
            id=uuid.uuid4(),
            tenant_id=tenant_a.id,
            email="staff@a.io",
            password_hash="x",
            full_name="Staff A",
            role=Role.TENANT_ADMIN,
        )
    )
    super_admin = await users.add(
        User(
            id=uuid.uuid4(),
            tenant_id=None,
            email="sa@platform.io",
            password_hash="x",
            full_name="SA",
            role=Role.SUPER_ADMIN,
        )
    )

    loaded = await users.get(user_a.id)
    assert loaded is not None and loaded.tenant_id == tenant_a.id

    loaded_sa = await users.get(super_admin.id)
    assert loaded_sa is not None and loaded_sa.tenant_id is None


async def test_message_history_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    """A leak here would put another tenant's customer messages into an AI prompt (E5-S2)."""
    tenant_a = await _make_tenant(db_session, "tenant-ma")
    tenant_b = await _make_tenant(db_session, "tenant-mb")
    outlet_a = await _make_outlet(db_session, tenant_a, "outlet-ma")
    conversations = SqlAlchemyConversationRepository(db_session)
    messages = SqlAlchemyMessageRepository(db_session)
    convo = await conversations.add(
        Conversation(
            id=uuid.uuid4(),
            tenant_id=tenant_a.id,
            outlet_id=outlet_a.id,
            customer_phone="6281234567890",
            last_message_at=datetime(2026, 7, 23, 10, 0, tzinfo=UTC),
        )
    )
    await messages.add(
        Message(
            id=uuid.uuid4(),
            conversation_id=convo.id,
            tenant_id=tenant_a.id,
            direction=MessageDirection.INBOUND,
            content="rahasia tenant A",
            wa_message_id="wa-iso-1",
        )
    )

    assert await messages.list_recent(tenant_b.id, convo.id, limit=10) == []
    assert len(await messages.list_recent(tenant_a.id, convo.id, limit=10)) == 1


async def test_anonymization_strips_the_customer_but_keeps_the_row(
    db_session: AsyncSession,
) -> None:
    """Retensi (PRD §12): anonimkan, jangan hapus — histori tetap terhitung."""
    tenant = await _make_tenant(db_session, "tenant-anon")
    outlet = await _make_outlet(db_session, tenant, "outlet-anon")
    conversations = SqlAlchemyConversationRepository(db_session)
    messages = SqlAlchemyMessageRepository(db_session)
    convo = await conversations.add(
        Conversation(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            outlet_id=outlet.id,
            customer_phone="6281234567890",
            customer_name="Andi",
            last_message_at=datetime(2025, 1, 1, tzinfo=UTC),
        )
    )
    await messages.add(
        Message(
            id=uuid.uuid4(),
            conversation_id=convo.id,
            tenant_id=tenant.id,
            direction=MessageDirection.INBOUND,
            content="nama saya Andi, alamat saya Jl. Rahasia 1",
            wa_message_id="wa-anon-1",
        )
    )
    await db_session.flush()

    due = await conversations.list_for_anonymization(datetime(2026, 1, 1, tzinfo=UTC), limit=10)
    assert [c.id for c in due] == [convo.id]

    due[0].anonymize(datetime(2026, 1, 2, tzinfo=UTC))
    await conversations.anonymize(due[0])

    stored = await conversations.get(tenant.id, convo.id)
    assert stored is not None  # the row survives, so analytics over that period still works
    assert stored.customer_name is None
    assert stored.customer_phone == f"anon:{convo.id}"
    assert stored.is_anonymized is True
    # The bodies go too: a thread whose messages still name the customer is not anonymous.
    rows = await messages.list_for_conversation(tenant.id, convo.id, limit=10, offset=0)
    assert [m.content for m in rows[0]] == [""]
    # And it is no longer offered to the job a second time.
    assert (
        await conversations.list_for_anonymization(datetime(2026, 1, 1, tzinfo=UTC), limit=10) == []
    )
