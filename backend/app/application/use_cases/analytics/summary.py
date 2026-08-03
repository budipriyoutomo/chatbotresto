"""E7-S6: basic analytics per outlet — volume, unanswered rate, latency (03 §10, F12).

Read-only and scoped exactly like conversations (15 §2): a brand manager's assignment is a set
of brands, so their visible outlets are resolved per request rather than denormalised — revoke
a brand and the next request already reports on less.

The window defaults to the last 30 days and is capped, because an unbounded range over the
messages table is a table scan an operator can trigger by pasting a stray date.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    AnalyticsRepository,
    AnalyticsWindow,
    DailyAnalytics,
    OutletAnalytics,
    OutletRepository,
)
from app.domain.errors import DomainValidationError
from app.domain.value_objects.role import Role

DEFAULT_WINDOW_DAYS = 30
MAX_WINDOW_DAYS = 366
# Same bound as the conversations screen: a tenant with more outlets than this in one brand is
# far beyond what the MVP targets (02-PRD §5).
MAX_ASSIGNED_OUTLETS = 500


def resolve_window(
    clock: Clock, starts_at: datetime | None, ends_at: datetime | None
) -> AnalyticsWindow:
    end = ends_at or clock.now()
    start = starts_at or end - timedelta(days=DEFAULT_WINDOW_DAYS)
    if start.tzinfo is None or end.tzinfo is None:
        # Naive input would silently be read as server-local time and shift every count.
        raise DomainValidationError("analytics window must be timezone-aware")
    if start >= end:
        raise DomainValidationError("analytics window must start before it ends")
    if end - start > timedelta(days=MAX_WINDOW_DAYS):
        raise DomainValidationError(f"analytics window cannot exceed {MAX_WINDOW_DAYS} days")
    return AnalyticsWindow(starts_at=start.astimezone(UTC), ends_at=end.astimezone(UTC))


async def visible_outlet_ids(
    outlets: OutletRepository, ctx: RequestContext, tenant_id: UUID
) -> frozenset[UUID] | None:
    """Which outlets this caller may see numbers for; None means "no narrowing" (15 §2)."""
    if ctx.role is Role.OUTLET_MANAGER:
        return ctx.outlet_ids
    if ctx.role is Role.BRAND_MANAGER:
        rows, _ = await outlets.list(
            tenant_id, None, limit=MAX_ASSIGNED_OUTLETS, offset=0, only_brand_ids=ctx.brand_ids
        )
        return frozenset(o.id for o in rows)
    return None


def _tenant_scope(ctx: RequestContext, tenant_id: UUID | None) -> UUID:
    if not ctx.is_super_admin:
        return ctx.require_tenant_id()
    if tenant_id is None:
        raise DomainValidationError("super_admin must specify tenant_id to read analytics")
    return tenant_id


class GetOutletAnalytics:
    def __init__(
        self, analytics: AnalyticsRepository, outlets: OutletRepository, clock: Clock
    ) -> None:
        self._analytics = analytics
        self._outlets = outlets
        self._clock = clock

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        starts_at: datetime | None,
        ends_at: datetime | None,
    ) -> tuple[list[OutletAnalytics], AnalyticsWindow]:
        scope = _tenant_scope(ctx, tenant_id)
        window = resolve_window(self._clock, starts_at, ends_at)
        rows = await self._analytics.outlet_summary(
            scope,
            window,
            only_outlet_ids=await visible_outlet_ids(self._outlets, ctx, scope),
        )
        return rows, window


class GetDailyAnalytics:
    def __init__(
        self, analytics: AnalyticsRepository, outlets: OutletRepository, clock: Clock
    ) -> None:
        self._analytics = analytics
        self._outlets = outlets
        self._clock = clock

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        outlet_id: UUID | None,
        starts_at: datetime | None,
        ends_at: datetime | None,
    ) -> tuple[list[DailyAnalytics], AnalyticsWindow]:
        scope = _tenant_scope(ctx, tenant_id)
        window = resolve_window(self._clock, starts_at, ends_at)
        visible = await visible_outlet_ids(self._outlets, ctx, scope)
        if outlet_id is not None and visible is not None and outlet_id not in visible:
            # Asking about someone else's outlet reads as "no data", never as a refusal that
            # would confirm the outlet exists (07 §1).
            return [], window
        rows = await self._analytics.daily_series(
            scope, window, outlet_id=outlet_id, only_outlet_ids=visible
        )
        return rows, window
