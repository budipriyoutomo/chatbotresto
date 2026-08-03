"""E7-S6: agregat analytics vs Postgres nyata — termasuk isolasi tenant (11 §5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import AnalyticsWindow
from app.domain.entities.brand import Brand
from app.domain.entities.conversation import Conversation
from app.domain.entities.message import Message
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.value_objects.message_direction import MessageDirection
from app.infrastructure.db.repositories.analytics_repository import SqlAlchemyAnalyticsRepository
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.conversation_repository import (
    SqlAlchemyConversationRepository,
)
from app.infrastructure.db.repositories.message_repository import SqlAlchemyMessageRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository

NOW = datetime(2026, 8, 1, 12, 0, tzinfo=UTC)
WINDOW = AnalyticsWindow(starts_at=NOW - timedelta(days=7), ends_at=NOW + timedelta(days=1))


async def _outlet(session: AsyncSession, slug: str) -> Outlet:
    tenant = await SqlAlchemyTenantRepository(session).add(
        Tenant(id=uuid.uuid4(), name=slug, slug=slug)
    )
    brand = await SqlAlchemyBrandRepository(session).add(
        Brand(id=uuid.uuid4(), tenant_id=tenant.id, name=slug, slug=f"b-{slug}")
    )
    return await SqlAlchemyOutletRepository(session).add(
        Outlet(id=uuid.uuid4(), tenant_id=tenant.id, brand_id=brand.id, name=slug, slug=slug)
    )


async def _thread(session: AsyncSession, outlet: Outlet, phone: str) -> Conversation:
    return await SqlAlchemyConversationRepository(session).add(
        Conversation(
            id=uuid.uuid4(),
            tenant_id=outlet.tenant_id,
            outlet_id=outlet.id,
            customer_phone=phone,
            last_message_at=NOW,
        )
    )


async def _message(
    session: AsyncSession,
    thread: Conversation,
    direction: MessageDirection,
    content: str,
    *,
    ai_model: str | None = None,
    latency: int | None = None,
    when: datetime = NOW,
) -> None:
    await SqlAlchemyMessageRepository(session).add(
        Message(
            id=uuid.uuid4(),
            conversation_id=thread.id,
            tenant_id=thread.tenant_id,
            direction=direction,
            content=content,
            wa_message_id=str(uuid.uuid4()),
            ai_model=ai_model,
            ai_latency_ms=latency,
            created_at=when,
        )
    )


async def test_outlet_summary_counts_volume_fallback_and_latency(db_session: AsyncSession) -> None:
    outlet = await _outlet(db_session, "an-a")
    thread = await _thread(db_session, outlet, "628111")
    await _message(db_session, thread, MessageDirection.INBOUND, "berapa harga kopi?")
    await _message(
        db_session, thread, MessageDirection.OUTBOUND, "IDR 24000", ai_model="x/y", latency=800
    )
    await _message(
        db_session,
        thread,
        MessageDirection.OUTBOUND,
        "Maaf, saya tidak memiliki informasi itu.",
        ai_model="x/y",
        latency=1200,
    )
    # Fallback: the pipeline never got an answer, so no model and no latency (E4-S3).
    await _message(db_session, thread, MessageDirection.OUTBOUND, "Maaf, sistem kami bermasalah.")
    await db_session.flush()

    rows = await SqlAlchemyAnalyticsRepository(db_session).outlet_summary(outlet.tenant_id, WINDOW)

    assert len(rows) == 1
    row = rows[0]
    assert row.outlet_id == outlet.id
    assert (row.inbound_messages, row.outbound_messages) == (1, 3)
    assert row.conversations == 1
    assert row.fallback_replies == 1
    # The fallback text is not counted as a "don't know": the model never answered at all.
    assert row.unknown_replies == 1
    assert row.ai_latency_ms_avg == 1000


async def test_analytics_are_isolated_between_tenants(db_session: AsyncSession) -> None:
    """A leak here would report another tenant's traffic volume as your own."""
    mine = await _outlet(db_session, "an-mine")
    theirs = await _outlet(db_session, "an-theirs")
    await _message(
        db_session, await _thread(db_session, mine, "628111"), MessageDirection.INBOUND, "halo"
    )
    await _message(
        db_session, await _thread(db_session, theirs, "628222"), MessageDirection.INBOUND, "halo"
    )
    await db_session.flush()

    repo = SqlAlchemyAnalyticsRepository(db_session)
    rows = await repo.outlet_summary(mine.tenant_id, WINDOW)

    assert [r.outlet_id for r in rows] == [mine.id]


async def test_an_empty_assignment_reports_nothing_not_everything(db_session: AsyncSession) -> None:
    outlet = await _outlet(db_session, "an-empty")
    await _message(
        db_session, await _thread(db_session, outlet, "628111"), MessageDirection.INBOUND, "halo"
    )
    await db_session.flush()

    rows = await SqlAlchemyAnalyticsRepository(db_session).outlet_summary(
        outlet.tenant_id, WINDOW, only_outlet_ids=frozenset()
    )

    assert rows == []


async def test_messages_outside_the_window_are_not_counted(db_session: AsyncSession) -> None:
    outlet = await _outlet(db_session, "an-window")
    thread = await _thread(db_session, outlet, "628111")
    await _message(
        db_session, thread, MessageDirection.INBOUND, "lama", when=NOW - timedelta(days=30)
    )
    await _message(db_session, thread, MessageDirection.INBOUND, "baru")
    await db_session.flush()

    rows = await SqlAlchemyAnalyticsRepository(db_session).outlet_summary(outlet.tenant_id, WINDOW)

    assert rows[0].inbound_messages == 1


async def test_daily_series_groups_by_day(db_session: AsyncSession) -> None:
    outlet = await _outlet(db_session, "an-daily")
    thread = await _thread(db_session, outlet, "628111")
    await _message(db_session, thread, MessageDirection.INBOUND, "hari ini")
    await _message(
        db_session, thread, MessageDirection.INBOUND, "kemarin", when=NOW - timedelta(days=1)
    )
    await db_session.flush()

    rows = await SqlAlchemyAnalyticsRepository(db_session).daily_series(outlet.tenant_id, WINDOW)

    assert [r.inbound_messages for r in rows] == [1, 1]
    assert rows[0].day < rows[1].day


async def test_declined_replies_are_counted_from_the_column_not_the_text(
    db_session: AsyncSession,
) -> None:
    """E7-S6 (keputusan 31 Jul 2026): angka berasal dari fakta tercatat, bukan tebakan ulang."""
    outlet = await _outlet(db_session, "an-declined")
    thread = await _thread(db_session, outlet, "628111")
    # Wording that the old phrase heuristic would have missed entirely.
    await SqlAlchemyMessageRepository(db_session).add(
        Message(
            id=uuid.uuid4(),
            conversation_id=thread.id,
            tenant_id=thread.tenant_id,
            direction=MessageDirection.OUTBOUND,
            content="Wah, itu di luar yang saya ketahui — coba tanya outletnya langsung ya.",
            wa_message_id=str(uuid.uuid4()),
            ai_model="x/y",
            ai_latency_ms=700,
            declined_to_answer=True,
            created_at=NOW,
        )
    )
    await db_session.flush()

    rows = await SqlAlchemyAnalyticsRepository(db_session).outlet_summary(outlet.tenant_id, WINDOW)

    assert rows[0].unknown_replies == 1
