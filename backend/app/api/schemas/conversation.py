"""Conversation/message read schemas (E4-S2, 07 §6). Read-only — no write model exists."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    outlet_id: UUID
    customer_phone: str
    customer_name: str | None
    detected_language: str | None
    status: str
    last_message_at: datetime | None
    created_at: datetime | None


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    direction: str
    content: str
    message_type: str
    wa_message_id: str | None
    # Empty on a fallback reply — that absence is what marks it as un-generated (E4-S3).
    ai_model: str | None
    ai_latency_ms: int | None
    created_at: datetime | None
