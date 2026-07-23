"""Outlet request/response schemas (07 §4). opening_hours validated in the use case."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OutletCreate(BaseModel):
    brand_id: UUID
    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(min_length=1, max_length=100)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    opening_hours: dict[str, Any] = Field(default_factory=dict)
    timezone: str = "Asia/Jakarta"


class OutletUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    opening_hours: dict[str, Any] | None = None
    timezone: str | None = None
    status: str | None = None


class OutletRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    brand_id: UUID
    name: str
    slug: str
    address: str | None
    city: str | None
    phone: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    opening_hours: dict[str, Any]
    timezone: str
    status: str
    created_at: datetime | None
    updated_at: datetime | None
