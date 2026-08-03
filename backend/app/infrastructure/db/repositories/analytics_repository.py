"""SQLAlchemy aggregates for E7-S6 (03 §10).

Every figure is computed in one query per endpoint rather than by loading messages into Python:
this table is the largest in the system and grows with traffic, so the aggregation belongs in
the database.

``unknown_replies`` reads ``messages.declined_to_answer``, written once at generation time
(migration 0002). It replaced a phrase-match over the reply text: that version silently
re-scored history whenever the phrase list changed, so two periods were never comparable.

Rows written before migration 0002 carry ``false`` — they were never classified, and guessing
retroactively would have made old periods look artificially clean.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, and_, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement, Label

from app.application.ports.repositories import AnalyticsWindow, DailyAnalytics, OutletAnalytics
from app.infrastructure.db.models.conversation import ConversationModel, MessageModel

OUTBOUND = "outbound"
INBOUND = "inbound"


def _counts() -> tuple[Label[int], Label[int], Label[int], Label[int]]:
    """The four counters every analytics query shares."""
    outbound = MessageModel.direction == OUTBOUND
    return (
        func.count(case((MessageModel.direction == INBOUND, 1))).label("inbound_messages"),
        func.count(case((outbound, 1))).label("outbound_messages"),
        # ai_model NULL on an outbound row means the pipeline sent the fallback (E4-S3). Exact.
        func.count(case((and_(outbound, MessageModel.ai_model.is_(None)), 1))).label(
            "fallback_replies"
        ),
        func.count(case((and_(outbound, MessageModel.declined_to_answer.is_(True)), 1))).label(
            "unknown_replies"
        ),
    )


class SqlAlchemyAnalyticsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _scoped(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        only_outlet_ids: frozenset[UUID] | None,
    ) -> list[ColumnElement[bool]]:
        conds = [
            MessageModel.tenant_id == tenant_id,
            MessageModel.created_at >= window.starts_at,
            MessageModel.created_at < window.ends_at,
        ]
        # An empty set matches nothing on purpose — a manager with no assignment sees no
        # numbers, which is not the same as seeing the whole tenant's (15 §2).
        if only_outlet_ids is not None:
            conds.append(ConversationModel.outlet_id.in_(only_outlet_ids))
        return conds

    async def outlet_summary(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        *,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> list[OutletAnalytics]:
        inbound, outbound, fallback, unknown = _counts()
        stmt: Select[tuple[UUID, int, int, int, int, int, float | None, float | None]] = (
            select(
                ConversationModel.outlet_id,
                func.count(func.distinct(MessageModel.conversation_id)).label("conversations"),
                inbound,
                outbound,
                fallback,
                unknown,
                func.avg(MessageModel.ai_latency_ms).label("latency_avg"),
                # percentile_cont is Postgres-native; the analytics endpoint is not expected to
                # run on anything else (05 §1).
                func.percentile_cont(literal(0.95))
                .within_group(MessageModel.ai_latency_ms.asc())
                .label("latency_p95"),
            )
            .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
            .where(*self._scoped(tenant_id, window, only_outlet_ids))
            .group_by(ConversationModel.outlet_id)
            .order_by(ConversationModel.outlet_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            OutletAnalytics(
                outlet_id=row[0],
                conversations=int(row[1]),
                inbound_messages=int(row[2]),
                outbound_messages=int(row[3]),
                fallback_replies=int(row[4]),
                unknown_replies=int(row[5]),
                ai_latency_ms_avg=None if row[6] is None else int(row[6]),
                ai_latency_ms_p95=None if row[7] is None else int(row[7]),
            )
            for row in rows
        ]

    async def daily_series(
        self,
        tenant_id: UUID,
        window: AnalyticsWindow,
        *,
        outlet_id: UUID | None = None,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> list[DailyAnalytics]:
        inbound, outbound, fallback, unknown = _counts()
        conds = self._scoped(tenant_id, window, only_outlet_ids)
        if outlet_id is not None:
            conds.append(ConversationModel.outlet_id == outlet_id)
        day = func.date_trunc("day", func.timezone("UTC", MessageModel.created_at)).label("day")
        stmt = (
            select(day, inbound, outbound, fallback, unknown)
            .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
            .where(*conds)
            .group_by(day)
            .order_by(day)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            DailyAnalytics(
                day=(
                    row[0].date()
                    if isinstance(row[0], datetime)
                    else datetime.fromisoformat(str(row[0])).replace(tzinfo=UTC).date()
                ),
                inbound_messages=int(row[1]),
                outbound_messages=int(row[2]),
                fallback_replies=int(row[3]),
                unknown_replies=int(row[4]),
            )
            for row in rows
        ]
