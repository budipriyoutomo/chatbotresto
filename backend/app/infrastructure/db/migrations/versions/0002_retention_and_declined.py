"""retention + declined-to-answer flag (Sprint 7 decisions, 31 Jul 2026)

Two product decisions land in one migration because both touch the conversation tables:

* **Retensi (PRD §12)** — customer threads are anonymised after a retention period rather than
  deleted, so volume/latency history survives while the personal data does not. ``anonymized_at``
  marks a row as already processed; without it the job cannot tell an anonymised thread from a
  fresh one and would keep rewriting rows forever.
* **E7-S6 accuracy (12 §5)** — ``declined_to_answer`` records at generation time that the model
  refused to invent, replacing the phrase-matching heuristic in analytics. Backfilled ``false``:
  historical rows were never classified, and guessing retroactively would make old periods
  incomparable with new ones in a way nobody could see from the numbers.

Revision ID: 0002_retention_declined
Revises: 0001_initial
Create Date: 2026-07-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_retention_declined"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Partial index: the retention job only ever looks for rows *not* yet anonymised, and those
    # become the minority as history accumulates.
    op.create_index(
        "ix_conversations_pending_anonymization",
        "conversations",
        ["last_message_at"],
        postgresql_where=sa.text("anonymized_at IS NULL"),
    )
    op.add_column(
        "messages",
        sa.Column(
            "declined_to_answer",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "declined_to_answer")
    op.drop_index("ix_conversations_pending_anonymization", table_name="conversations")
    op.drop_column("conversations", "anonymized_at")
