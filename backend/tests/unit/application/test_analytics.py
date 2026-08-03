"""E7-S6: analytics dasar — jendela waktu, scope per assignment (03 §10, 15 §2)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.application.context import RequestContext
from app.application.ports.repositories import AnalyticsWindow, DailyAnalytics, OutletAnalytics
from app.application.use_cases.analytics.summary import (
    DEFAULT_WINDOW_DAYS,
    MAX_WINDOW_DAYS,
    GetDailyAnalytics,
    GetOutletAnalytics,
)
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.errors import DomainValidationError
from app.domain.value_objects.role import Role
from tests.fakes import FakeClock, FakeOutletRepository

TENANT = uuid.uuid4()
NOW = datetime(2026, 8, 1, 12, 0, tzinfo=UTC)

BRAND_MINE = Brand(id=uuid.uuid4(), tenant_id=TENANT, name="Kopi", slug="kopi")
BRAND_OTHER = Brand(id=uuid.uuid4(), tenant_id=TENANT, name="Teh", slug="teh")
OUTLET_MINE = Outlet(
    id=uuid.uuid4(), tenant_id=TENANT, brand_id=BRAND_MINE.id, name="Sudirman", slug="sudirman"
)
OUTLET_OTHER = Outlet(
    id=uuid.uuid4(), tenant_id=TENANT, brand_id=BRAND_OTHER.id, name="Thamrin", slug="thamrin"
)


class FakeAnalyticsRepository:
    """Records the scope it was asked for — that is the thing worth asserting on."""

    def __init__(self) -> None:
        self.summary_calls: list[
            tuple[uuid.UUID, AnalyticsWindow, frozenset[uuid.UUID] | None]
        ] = []
        self.daily_calls: list[tuple[uuid.UUID | None, frozenset[uuid.UUID] | None]] = []

    async def outlet_summary(self, tenant_id, window, *, only_outlet_ids=None):  # type: ignore[no-untyped-def]
        self.summary_calls.append((tenant_id, window, only_outlet_ids))
        return [
            OutletAnalytics(
                outlet_id=OUTLET_MINE.id,
                conversations=3,
                inbound_messages=10,
                outbound_messages=10,
                fallback_replies=1,
                unknown_replies=2,
                ai_latency_ms_avg=900,
                ai_latency_ms_p95=1800,
            )
        ]

    async def daily_series(self, tenant_id, window, *, outlet_id=None, only_outlet_ids=None):  # type: ignore[no-untyped-def]
        self.daily_calls.append((outlet_id, only_outlet_ids))
        return [
            DailyAnalytics(
                day=NOW.date(),
                inbound_messages=4,
                outbound_messages=4,
                fallback_replies=0,
                unknown_replies=1,
            )
        ]


def ctx(role: Role, *, brands: set[uuid.UUID] | None = None, outlets: set[uuid.UUID] | None = None):
    return RequestContext(
        user_id=uuid.uuid4(),
        role=role,
        tenant_id=None if role is Role.SUPER_ADMIN else TENANT,
        brand_ids=frozenset(brands or set()),
        outlet_ids=frozenset(outlets or set()),
    )


def _outlets() -> FakeOutletRepository:
    return FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER])


def _summary(repo: FakeAnalyticsRepository) -> GetOutletAnalytics:
    return GetOutletAnalytics(repo, _outlets(), FakeClock(NOW))  # type: ignore[arg-type]


class TestWindow:
    async def test_defaults_to_the_last_thirty_days(self) -> None:
        repo = FakeAnalyticsRepository()

        _, window = await _summary(repo).execute(ctx(Role.TENANT_ADMIN), None, None, None)

        assert window.ends_at == NOW
        assert window.starts_at == NOW - timedelta(days=DEFAULT_WINDOW_DAYS)

    async def test_a_naive_datetime_is_rejected_rather_than_guessed(self) -> None:
        """Reading it as server-local time would shift every count by the offset."""
        repo = FakeAnalyticsRepository()

        with pytest.raises(DomainValidationError):
            await _summary(repo).execute(
                ctx(Role.TENANT_ADMIN),
                None,
                datetime(2026, 7, 1),
                NOW,  # noqa: DTZ001
            )

    async def test_a_backwards_window_is_rejected(self) -> None:
        repo = FakeAnalyticsRepository()

        with pytest.raises(DomainValidationError):
            await _summary(repo).execute(ctx(Role.TENANT_ADMIN), None, NOW, NOW - timedelta(days=1))

    async def test_an_unbounded_range_is_capped(self) -> None:
        """A stray year in a date box must not turn into a full scan of the messages table."""
        repo = FakeAnalyticsRepository()

        with pytest.raises(DomainValidationError):
            await _summary(repo).execute(
                ctx(Role.TENANT_ADMIN), None, NOW - timedelta(days=MAX_WINDOW_DAYS + 1), NOW
            )


class TestScope:
    async def test_tenant_admin_sees_every_outlet(self) -> None:
        repo = FakeAnalyticsRepository()

        await _summary(repo).execute(ctx(Role.TENANT_ADMIN), None, None, None)

        assert repo.summary_calls[0][2] is None  # no narrowing

    async def test_outlet_manager_is_narrowed_to_their_own_outlets(self) -> None:
        repo = FakeAnalyticsRepository()

        await _summary(repo).execute(
            ctx(Role.OUTLET_MANAGER, outlets={OUTLET_MINE.id}), None, None, None
        )

        assert repo.summary_calls[0][2] == frozenset({OUTLET_MINE.id})

    async def test_brand_manager_is_narrowed_to_the_outlets_of_their_brands(self) -> None:
        repo = FakeAnalyticsRepository()

        await _summary(repo).execute(
            ctx(Role.BRAND_MANAGER, brands={BRAND_MINE.id}), None, None, None
        )

        assert repo.summary_calls[0][2] == frozenset({OUTLET_MINE.id})

    async def test_a_manager_with_no_assignment_is_narrowed_to_nothing_not_everything(self) -> None:
        repo = FakeAnalyticsRepository()

        await _summary(repo).execute(ctx(Role.OUTLET_MANAGER), None, None, None)

        assert repo.summary_calls[0][2] == frozenset()

    async def test_super_admin_must_name_a_tenant(self) -> None:
        repo = FakeAnalyticsRepository()

        with pytest.raises(DomainValidationError):
            await _summary(repo).execute(ctx(Role.SUPER_ADMIN), None, None, None)


class TestDailySeries:
    def _daily(self, repo: FakeAnalyticsRepository) -> GetDailyAnalytics:
        return GetDailyAnalytics(repo, _outlets(), FakeClock(NOW))  # type: ignore[arg-type]

    async def test_returns_a_row_per_day(self) -> None:
        repo = FakeAnalyticsRepository()

        rows, _ = await self._daily(repo).execute(ctx(Role.TENANT_ADMIN), None, None, None, None)

        assert [r.day for r in rows] == [NOW.date()]

    async def test_asking_about_someone_elses_outlet_returns_no_data_not_an_error(self) -> None:
        """An error would confirm the outlet exists; empty says nothing either way (07 §1)."""
        repo = FakeAnalyticsRepository()

        rows, _ = await self._daily(repo).execute(
            ctx(Role.OUTLET_MANAGER, outlets={OUTLET_MINE.id}),
            None,
            OUTLET_OTHER.id,
            None,
            None,
        )

        assert rows == []
        assert repo.daily_calls == []  # the query never ran
