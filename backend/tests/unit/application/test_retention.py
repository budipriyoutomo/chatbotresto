"""Retensi data percakapan (PRD §12, keputusan 31 Jul 2026): anonimkan, jangan hapus."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.application.use_cases.messaging.retention import (
    DEFAULT_RETENTION_DAYS,
    AnonymizeOldConversations,
)
from app.domain.entities.conversation import Conversation
from tests.fakes import FakeClock, FakeConversationRepository, FakeMetricsSink

TENANT = uuid.uuid4()
OUTLET = uuid.uuid4()
NOW = datetime(2026, 8, 1, 12, 0, tzinfo=UTC)


def _thread(phone: str, *, days_idle: int, name: str | None = "Andi") -> Conversation:
    return Conversation(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        outlet_id=OUTLET,
        customer_phone=phone,
        customer_name=name,
        last_message_at=NOW - timedelta(days=days_idle),
    )


def _job(repo: FakeConversationRepository, **kw: object) -> AnonymizeOldConversations:
    return AnonymizeOldConversations(repo, FakeClock(NOW), **kw)  # type: ignore[arg-type]


class TestAnonymizeOldConversations:
    async def test_an_idle_thread_loses_what_identifies_the_customer(self) -> None:
        thread = _thread("6281234567890", days_idle=DEFAULT_RETENTION_DAYS + 1)
        repo = FakeConversationRepository([thread])

        processed = await _job(repo).execute()

        assert processed == 1
        assert thread.customer_name is None
        assert thread.customer_phone == f"anon:{thread.id}"
        assert thread.is_anonymized is True

    async def test_the_row_survives_so_history_stays_countable(self) -> None:
        """Deleting would silently rewrite last year's analytics on every run."""
        thread = _thread("6281234567890", days_idle=DEFAULT_RETENTION_DAYS + 1)
        repo = FakeConversationRepository([thread])

        await _job(repo).execute()

        assert await repo.get(TENANT, thread.id) is not None
        assert thread.last_message_at is not None  # the timestamp analytics groups by

    async def test_a_recent_thread_is_left_alone(self) -> None:
        thread = _thread("6281234567890", days_idle=DEFAULT_RETENTION_DAYS - 1)
        repo = FakeConversationRepository([thread])

        processed = await _job(repo).execute()

        assert processed == 0
        assert thread.customer_name == "Andi"

    async def test_running_twice_changes_nothing_the_second_time(self) -> None:
        """It runs unattended, so a repeat pass must be a no-op, not a rewrite."""
        thread = _thread("6281234567890", days_idle=DEFAULT_RETENTION_DAYS + 1)
        repo = FakeConversationRepository([thread])

        first = await _job(repo).execute()
        pseudonym = thread.customer_phone
        second = await _job(repo).execute()

        assert (first, second) == (1, 0)
        assert thread.customer_phone == pseudonym

    async def test_the_pseudonym_keeps_the_outlet_phone_pair_unique(self) -> None:
        """`customer_phone` is NOT NULL and half a UNIQUE key — blanking it would collide."""
        a = _thread("628111", days_idle=DEFAULT_RETENTION_DAYS + 1)
        b = _thread("628222", days_idle=DEFAULT_RETENTION_DAYS + 1)
        repo = FakeConversationRepository([a, b])

        await _job(repo).execute()

        assert a.customer_phone != b.customer_phone

    async def test_one_run_is_bounded_so_a_backlog_cannot_hold_a_transaction_open(self) -> None:
        threads = [_thread(f"62811{i}", days_idle=DEFAULT_RETENTION_DAYS + 1) for i in range(10)]
        repo = FakeConversationRepository(threads)

        processed = await _job(repo, batch_size=4).execute()

        assert processed == 4

    async def test_the_run_is_counted_for_observability(self) -> None:
        metrics = FakeMetricsSink()
        repo = FakeConversationRepository([_thread("628111", days_idle=DEFAULT_RETENTION_DAYS + 1)])

        await _job(repo, metrics=metrics).execute()

        assert metrics.names() == ["conversations_anonymized"]

    async def test_a_quiet_run_emits_nothing(self) -> None:
        metrics = FakeMetricsSink()
        repo = FakeConversationRepository([_thread("628111", days_idle=1)])

        await _job(repo, metrics=metrics).execute()

        assert metrics.counters == []
