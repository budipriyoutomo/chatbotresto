"""Menu request/response schemas (07 §4). Price is rendered as a fixed 2-decimal string."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.menu_item import MenuItem


class MenuItemCreate(BaseModel):
    brand_id: UUID
    outlet_id: UUID | None = None
    name: str = Field(min_length=1, max_length=200)
    price: Decimal
    currency: str = Field(default="IDR", min_length=3, max_length=3)
    category: str | None = Field(default=None, max_length=100)
    description: str | None = None
    is_available: bool = True
    image_url: str | None = Field(default=None, max_length=500)


class MenuItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    price: Decimal | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    category: str | None = Field(default=None, max_length=100)
    description: str | None = None
    is_available: bool | None = None
    image_url: str | None = Field(default=None, max_length=500)


class MenuItemRead(BaseModel):
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None
    name: str
    price: str
    currency: str
    category: str | None
    description: str | None
    is_available: bool
    image_url: str | None
    created_at: datetime | None
    updated_at: datetime | None

    @classmethod
    def from_entity(cls, item: MenuItem) -> MenuItemRead:
        return cls(
            id=item.id,
            tenant_id=item.tenant_id,
            brand_id=item.brand_id,
            outlet_id=item.outlet_id,
            name=item.name,
            price=f"{item.price.amount:.2f}",
            currency=item.price.currency,
            category=item.category,
            description=item.description,
            is_available=item.is_available,
            image_url=item.image_url,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
