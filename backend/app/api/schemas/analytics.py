"""Analytics read schemas (E7-S6, 03 §10).

Ratios are computed here rather than in SQL so the counts they came from travel with them: a
rate on its own hides that it was 1-of-2, and an operator needs to see the denominator before
acting on it.
"""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


def _ratio(part: int, whole: int) -> float:
    return round(part / whole, 4) if whole else 0.0


class OutletAnalyticsRead(BaseModel):
    outlet_id: UUID
    conversations: int
    inbound_messages: int
    outbound_messages: int
    fallback_replies: int
    fallback_rate: float
    unknown_replies: int
    unknown_rate: float
    ai_latency_ms_avg: int | None
    ai_latency_ms_p95: int | None

    @classmethod
    def of(cls, row: object) -> OutletAnalyticsRead:
        r = row  # typed loosely so the DTO stays an application concern
        return cls(
            outlet_id=r.outlet_id,  # type: ignore[attr-defined]
            conversations=r.conversations,  # type: ignore[attr-defined]
            inbound_messages=r.inbound_messages,  # type: ignore[attr-defined]
            outbound_messages=r.outbound_messages,  # type: ignore[attr-defined]
            fallback_replies=r.fallback_replies,  # type: ignore[attr-defined]
            fallback_rate=_ratio(r.fallback_replies, r.outbound_messages),  # type: ignore[attr-defined]
            unknown_replies=r.unknown_replies,  # type: ignore[attr-defined]
            unknown_rate=_ratio(r.unknown_replies, r.outbound_messages),  # type: ignore[attr-defined]
            ai_latency_ms_avg=r.ai_latency_ms_avg,  # type: ignore[attr-defined]
            ai_latency_ms_p95=r.ai_latency_ms_p95,  # type: ignore[attr-defined]
        )


class DailyAnalyticsRead(BaseModel):
    day: date
    inbound_messages: int
    outbound_messages: int
    fallback_replies: int
    unknown_replies: int


class AnalyticsMeta(BaseModel):
    starts_at: datetime
    ends_at: datetime
    # Stated in the payload, not only in the docs: a consumer plotting this must know that one
    # of the two rates is a heuristic (see domain/services/answer_classification.py).
    unknown_rate_is_approximate: bool = True
