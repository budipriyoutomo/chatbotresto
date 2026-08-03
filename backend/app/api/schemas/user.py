"""User request/response schemas (E2-S4, 07 §4 catatan users).

``UserRead`` has no ``password_hash`` field and never will: the response model is the last
place a hash could leak, and leaving it out here makes that structural rather than a habit.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.application.use_cases.identity.users import MIN_PASSWORD_LENGTH
from app.domain.value_objects.role import Role


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)
    full_name: str = Field(min_length=1, max_length=150)
    role: Role
    # Honoured only for a super_admin caller; a tenant admin's own tenant always wins (15 §1).
    tenant_id: UUID | None = None
    brand_ids: list[UUID] = Field(default_factory=list)
    outlet_ids: list[UUID] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    password: str | None = Field(default=None, min_length=MIN_PASSWORD_LENGTH, max_length=200)
    is_active: bool | None = None
    role: Role | None = None
    # Absent means "leave as is"; an empty list means "clear every assignment".
    brand_ids: list[UUID] | None = None
    outlet_ids: list[UUID] | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID | None
    email: str
    full_name: str
    role: Role
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None
