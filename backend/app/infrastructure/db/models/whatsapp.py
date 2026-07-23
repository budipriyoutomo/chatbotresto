"""ORM model for whatsapp_instances — 1 outlet : 1 WA number (06-ERD.md §3.5)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.models.mixins import TimestampMixin, uuid_pk


class WhatsappInstanceModel(Base, TimestampMixin):
    __tablename__ = "whatsapp_instances"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("outlets.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    phone_number: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    wuzapi_instance_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    wuzapi_token: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="disconnected")
    last_connected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    webhook_secret: Mapped[str] = mapped_column(String(255), nullable=False)
