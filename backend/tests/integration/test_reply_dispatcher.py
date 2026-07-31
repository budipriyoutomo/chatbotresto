"""E6-S4 + E5-S2: background reply dispatcher against real Postgres.

Opens its own session, builds the outlet context from it, and commits the outbound row.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.use_cases.messaging.handle_incoming_message import ReplyContext
from app.domain.entities.brand import Brand
from app.domain.entities.conversation import Conversation
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.services.fallback_message import fallback_text
from app.domain.value_objects.message_direction import MessageDirection
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.conversation_repository import (
    SqlAlchemyConversationRepository,
)
from app.infrastructure.db.repositories.message_repository import SqlAlchemyMessageRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository
from app.infrastructure.messaging.reply_dispatcher import WhatsappReplyDispatcher
from app.infrastructure.messaging.throttle import InMemoryFixedWindowThrottle
from tests.fakes import FakeAiGateway, FakeClock, FakeWhatsappGateway

AI_TEXT = "Kami buka 09.00-22.00 setiap hari."


def _dispatcher(
    factory: async_sessionmaker[AsyncSession],
    gateway: FakeWhatsappGateway,
    *,
    max_replies: int = 5,
    ai: FakeAiGateway | None = None,
) -> WhatsappReplyDispatcher:
    return WhatsappReplyDispatcher(
        factory,
        gateway,
        InMemoryFixedWindowThrottle(max_hits=max_replies, window_seconds=60),
        FakeClock(),
        ai or FakeAiGateway(text=AI_TEXT),
    )


def _ctx(
    tenant_id: uuid.UUID, outlet_id: uuid.UUID, conversation_id: uuid.UUID, text: str = "halo"
) -> ReplyContext:
    return ReplyContext(
        tenant_id=tenant_id,
        outlet_id=outlet_id,
        conversation_id=conversation_id,
        inbound_message_id=uuid.uuid4(),
        wuzapi_instance_id="wz-17",
        wuzapi_token="tok-17",  # noqa: S106 - fixture value, not a credential
        customer_phone="6281234567890",
        inbound_text=text,
    )


async def _seed_conversation(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    async with factory() as session:
        tenant = await SqlAlchemyTenantRepository(session).add(
            Tenant(id=uuid.uuid4(), name="Grup", slug="grup-rd")
        )
        brand = await SqlAlchemyBrandRepository(session).add(
            Brand(id=uuid.uuid4(), tenant_id=tenant.id, name="Kopi", slug="kopi-rd")
        )
        outlet = await SqlAlchemyOutletRepository(session).add(
            Outlet(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                brand_id=brand.id,
                name="Sudirman",
                slug="sudirman-rd",
            )
        )
        conversation = await SqlAlchemyConversationRepository(session).add(
            Conversation(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                outlet_id=outlet.id,
                customer_phone="6281234567890",
                last_message_at=datetime(2026, 7, 24, 10, 0, tzinfo=UTC),
            )
        )
        await session.commit()
        return tenant.id, outlet.id, conversation.id


async def test_dispatcher_sends_the_ai_answer_and_commits_the_outbound_row(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    tenant_id, outlet_id, conversation_id = await _seed_conversation(db_session_factory)
    gateway = FakeWhatsappGateway()
    ai = FakeAiGateway(text=AI_TEXT)

    await _dispatcher(db_session_factory, gateway, ai=ai).dispatch(
        _ctx(tenant_id, outlet_id, conversation_id, "Jam buka sampai jam berapa?")
    )

    assert gateway.sent == [{"instance_id": "wz-17", "to": "6281234567890", "text": AI_TEXT}]
    # The prompt was built from the very session the dispatcher opened.
    assert "asisten WhatsApp resmi untuk Sudirman (Kopi)" in ai.calls[0][0].content
    # A fresh session proves the background task committed rather than leaving it in its own unit.
    async with db_session_factory() as session:
        messages = SqlAlchemyMessageRepository(session)
        assert await messages.exists_by_wa_message_id("out-1") is True
        stored = await SqlAlchemyConversationRepository(session).get(tenant_id, conversation_id)
        assert stored is not None


async def test_dispatcher_respects_the_reply_throttle(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    tenant_id, outlet_id, conversation_id = await _seed_conversation(db_session_factory)
    gateway = FakeWhatsappGateway()
    ctx = _ctx(tenant_id, outlet_id, conversation_id)
    dispatcher = _dispatcher(db_session_factory, gateway, max_replies=1)

    await dispatcher.dispatch(ctx)
    await dispatcher.dispatch(ctx)

    assert len(gateway.sent) == 1
    async with db_session_factory() as session:
        assert await SqlAlchemyMessageRepository(session).exists_by_wa_message_id("out-2") is False


async def test_outbound_row_carries_direction_and_generation_metadata(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """E4-S3: the model that answered and its latency land on the row."""
    tenant_id, outlet_id, conversation_id = await _seed_conversation(db_session_factory)

    await _dispatcher(db_session_factory, FakeWhatsappGateway()).dispatch(
        _ctx(tenant_id, outlet_id, conversation_id)
    )

    async with db_session_factory() as session:
        rows = (
            await session.execute(
                text(
                    "SELECT direction, content, ai_model, ai_latency_ms "
                    "FROM messages WHERE tenant_id = :t"
                ),
                {"t": tenant_id},
            )
        ).all()
    assert rows == [(MessageDirection.OUTBOUND.value, AI_TEXT, "fake/model-1", 42)]


async def test_unconfigured_ai_still_answers_with_the_fallback(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    tenant_id, outlet_id, conversation_id = await _seed_conversation(db_session_factory)
    gateway = FakeWhatsappGateway()

    await WhatsappReplyDispatcher(
        db_session_factory,
        gateway,
        InMemoryFixedWindowThrottle(max_hits=5, window_seconds=60),
        FakeClock(),
        None,
    ).dispatch(_ctx(tenant_id, outlet_id, conversation_id))

    assert gateway.sent[0]["text"] == fallback_text("id")
    async with db_session_factory() as session:
        rows = (
            await session.execute(
                text("SELECT ai_model FROM messages WHERE tenant_id = :t"), {"t": tenant_id}
            )
        ).all()
    assert rows == [(None,)]
