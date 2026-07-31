"""Promotion request/response schemas (07 §4). Window ordering validated in the use case."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PromotionCreate(BaseModel):
    brand_id: UUID
    outlet_id: UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    starts_at: datetime
    ends_at: datetime | None = None
    is_active: bool = True
    terms: str | None = None


class PromotionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool | None = None
    terms: str | None = None


class PromotionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    is_active: bool
    terms: str | None
    created_at: datetime | None
    updated_at: datetime | None
