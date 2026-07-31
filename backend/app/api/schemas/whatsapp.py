"""WhatsApp instance request/response schemas (07 §5).

``wuzapi_token`` and ``webhook_secret`` are absent from every response model by construction —
they are not optional fields that could be switched on, they simply do not exist here.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class WhatsappInstanceCreate(BaseModel):
    outlet_id: UUID
    phone_number: str = Field(min_length=1, max_length=30)


class WhatsappInstanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    outlet_id: UUID
    phone_number: str
    wuzapi_instance_id: str
    status: str
    last_connected_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None


class WhatsappInstanceStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    last_connected_at: datetime | None


class PairingCodeRead(BaseModel):
    qr_code: str
    expires_in: int | None = None
