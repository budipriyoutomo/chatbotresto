"""Message entity — one row per inbound/outbound message (06-ERD.md §3.11).

``tenant_id`` is denormalised here purely for isolation filtering (14 §5). ``wa_message_id``
is the WUZAPI id and is globally UNIQUE — it is the webhook idempotency key.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.value_objects.message_direction import MessageDirection


@dataclass
class Message:
    id: UUID
    conversation_id: UUID
    tenant_id: UUID
    direction: MessageDirection
    content: str
    message_type: str = "text"
    wa_message_id: str | None = None
    ai_model: str | None = None
    ai_latency_ms: int | None = None
    created_at: datetime | None = None
