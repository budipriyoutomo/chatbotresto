"""Auth request/response schemas (07 §3)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr

from app.domain.value_objects.role import Role


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: EmailStr
    role: Role
    tenant_id: UUID | None


class TokenData(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth token type label, not a secret
    expires_in: int
    user: UserRead


class MeRead(BaseModel):
    user: UserRead
    brand_ids: list[UUID]
    outlet_ids: list[UUID]
