"""WhatsappInstance entity — one outlet's WhatsApp number and its WUZAPI session (06 §3.5).

``wuzapi_token`` and ``webhook_secret`` are held in plaintext inside the process only; the
repository encrypts the token at rest (03 §8) and the API layer never serialises either field.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.value_objects.whatsapp_status import WhatsappStatus


@dataclass
class WhatsappInstance:
    id: UUID
    tenant_id: UUID
    outlet_id: UUID
    phone_number: str
    wuzapi_instance_id: str
    wuzapi_token: str
    webhook_secret: str
    status: WhatsappStatus = WhatsappStatus.DISCONNECTED
    last_connected_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def is_connected(self) -> bool:
        return self.status is WhatsappStatus.CONNECTED

    def apply_status(self, status: WhatsappStatus, now: datetime) -> None:
        """Move to a new connection state, stamping ``last_connected_at`` on connect."""
        self.status = status
        if status is WhatsappStatus.CONNECTED:
            self.last_connected_at = now
        self.updated_at = now
