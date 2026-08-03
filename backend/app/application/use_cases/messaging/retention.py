"""Retention of customer conversation data (PRD §12, decided 31 Jul 2026).

The decision was **anonymise, do not delete**: a thread idle longer than the retention period
loses everything that identifies the customer — phone, name, and the message bodies — while the
row itself survives so volume, latency, and fallback history stay comparable across periods.

Deleting would have been simpler, and would also have silently rewritten last year's analytics
every time the job ran.

Idempotent by construction: ``anonymized_at`` marks a thread as done, and the repository only
ever hands back rows where it is NULL. Running the job twice is a no-op, which matters because
it runs unattended.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from app.application.ports.clock import Clock
from app.application.ports.metrics import MetricsSink, NullMetricsSink
from app.application.ports.repositories import ConversationRepository

logger = logging.getLogger(__name__)

# 180 days ≈ 6 months (PRD §12 decision). Long enough for a season-over-season comparison,
# short enough that personal data is not kept "just in case".
DEFAULT_RETENTION_DAYS = 180

# Bounded per run so one pass over a long-neglected database cannot hold a transaction open
# for minutes; the job simply catches up on the next tick.
DEFAULT_BATCH_SIZE = 500

CONVERSATIONS_ANONYMIZED = "conversations_anonymized"


class AnonymizeOldConversations:
    def __init__(
        self,
        conversations: ConversationRepository,
        clock: Clock,
        *,
        retention_days: int = DEFAULT_RETENTION_DAYS,
        batch_size: int = DEFAULT_BATCH_SIZE,
        metrics: MetricsSink | None = None,
    ) -> None:
        self._conversations = conversations
        self._clock = clock
        self._retention_days = retention_days
        self._batch_size = batch_size
        self._metrics = metrics or NullMetricsSink()

    async def execute(self) -> int:
        """Anonymise one batch; returns how many threads were processed."""
        now = self._clock.now()
        cutoff = now - timedelta(days=self._retention_days)
        stale = await self._conversations.list_for_anonymization(cutoff, limit=self._batch_size)
        for conversation in stale:
            conversation.anonymize(now)
            await self._conversations.anonymize(conversation)
        if stale:
            # Ids only — the whole point of this job is to stop holding the rest.
            logger.info("anonymized %d conversations older than %s", len(stale), cutoff.date())
            self._metrics.increment(CONVERSATIONS_ANONYMIZED, count=str(len(stale)))
        return len(stale)
