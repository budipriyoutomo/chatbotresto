"""User CRUD endpoints (E2-S4, 07 §4). SA/TA only; assignments stay inside the tenant."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import (
    get_brand_repo,
    get_clock,
    get_current_context,
    get_hasher,
    get_outlet_repo,
    get_user_repo,
)
from app.api.schemas.common import ok, page_meta
from app.api.schemas.user import UserCreate, UserRead, UserUpdate
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    OutletRepository,
    UserRepository,
)
from app.application.ports.security import PasswordHasher
from app.application.use_cases.identity.users import (
    CreateUser,
    DeleteUser,
    GetUser,
    ListUsers,
    NewUser,
    UpdateUser,
    UserChanges,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", status_code=201)
async def create_user(
    payload: UserCreate,
    ctx: RequestContext = Depends(get_current_context),
    users: UserRepository = Depends(get_user_repo),
    brands: BrandRepository = Depends(get_brand_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    hasher: PasswordHasher = Depends(get_hasher),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    user = await CreateUser(users, brands, outlets, hasher, clock).execute(
        ctx,
        NewUser(
            email=str(payload.email),
            password=payload.password,
            full_name=payload.full_name,
            role=payload.role,
            tenant_id=payload.tenant_id,
            brand_ids=frozenset(payload.brand_ids),
            outlet_ids=frozenset(payload.outlet_ids),
        ),
    )
    return ok(UserRead.model_validate(user))


@router.get("")
async def list_users(
    ctx: RequestContext = Depends(get_current_context),
    users: UserRepository = Depends(get_user_repo),
    tenant_id: UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    items, total = await ListUsers(users).execute(ctx, tenant_id, page, per_page)
    return ok([UserRead.model_validate(u) for u in items], page_meta(page, per_page, total))


@router.get("/{user_id}")
async def get_user(
    user_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    users: UserRepository = Depends(get_user_repo),
) -> dict[str, Any]:
    user = await GetUser(users).execute(ctx, user_id)
    return ok(UserRead.model_validate(user))


@router.patch("/{user_id}")
async def update_user(
    user_id: UUID,
    payload: UserUpdate,
    ctx: RequestContext = Depends(get_current_context),
    users: UserRepository = Depends(get_user_repo),
    brands: BrandRepository = Depends(get_brand_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    hasher: PasswordHasher = Depends(get_hasher),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    user = await UpdateUser(users, brands, outlets, hasher, clock).execute(
        ctx,
        user_id,
        UserChanges(
            full_name=payload.full_name,
            password=payload.password,
            is_active=payload.is_active,
            role=payload.role,
            brand_ids=None if payload.brand_ids is None else frozenset(payload.brand_ids),
            outlet_ids=None if payload.outlet_ids is None else frozenset(payload.outlet_ids),
        ),
    )
    return ok(UserRead.model_validate(user))


@router.delete("/{user_id}", status_code=204)
async def delete_user(
    user_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    users: UserRepository = Depends(get_user_repo),
    clock: Clock = Depends(get_clock),
) -> Response:
    await DeleteUser(users, clock).execute(ctx, user_id)
    return Response(status_code=204)
