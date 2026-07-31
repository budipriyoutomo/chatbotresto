"""FAQ request/response schemas (07 §4)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FaqCreate(BaseModel):
    brand_id: UUID
    outlet_id: UUID | None = None
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    is_active: bool = True
    sort_order: int = 0


class FaqUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=1)
    answer: str | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    sort_order: int | None = None


class FaqRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None
    question: str
    answer: str
    is_active: bool
    sort_order: int
    created_at: datetime | None
    updated_at: datetime | None
