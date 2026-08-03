"""Analytics endpoints (E7-S6, 03 §10). Read-only, scoped like conversations (15 §2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_analytics_repo, get_clock, get_current_context, get_outlet_repo
from app.api.schemas.analytics import AnalyticsMeta, DailyAnalyticsRead, OutletAnalyticsRead
from app.api.schemas.common import ok
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import AnalyticsRepository, OutletRepository
from app.application.use_cases.analytics.summary import GetDailyAnalytics, GetOutletAnalytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/outlets")
async def outlet_summary(
    ctx: RequestContext = Depends(get_current_context),
    analytics: AnalyticsRepository = Depends(get_analytics_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
    tenant_id: UUID | None = Query(default=None),
    starts_at: datetime | None = Query(default=None),
    ends_at: datetime | None = Query(default=None),
) -> dict[str, Any]:
    rows, window = await GetOutletAnalytics(analytics, outlets, clock).execute(
        ctx, tenant_id, starts_at, ends_at
    )
    return ok(
        [OutletAnalyticsRead.of(row) for row in rows],
        AnalyticsMeta(starts_at=window.starts_at, ends_at=window.ends_at).model_dump(),
    )


@router.get("/daily")
async def daily_series(
    ctx: RequestContext = Depends(get_current_context),
    analytics: AnalyticsRepository = Depends(get_analytics_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    clock: Clock = Depends(get_clock),
    tenant_id: UUID | None = Query(default=None),
    outlet_id: UUID | None = Query(default=None),
    starts_at: datetime | None = Query(default=None),
    ends_at: datetime | None = Query(default=None),
) -> dict[str, Any]:
    rows, window = await GetDailyAnalytics(analytics, outlets, clock).execute(
        ctx, tenant_id, outlet_id, starts_at, ends_at
    )
    return ok(
        [DailyAnalyticsRead.model_validate(row, from_attributes=True) for row in rows],
        AnalyticsMeta(starts_at=window.starts_at, ends_at=window.ends_at).model_dump(),
    )
