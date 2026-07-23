"""Auth endpoints: login, refresh, me (07 §3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.api.deps import (
    get_clock,
    get_current_context,
    get_hasher,
    get_tenant_repo,
    get_throttle,
    get_token_service,
    get_user_repo,
)
from app.api.schemas.auth import LoginRequest, MeRead, RefreshRequest, TokenData, UserRead
from app.api.schemas.common import ok
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import TenantRepository, UserRepository
from app.application.ports.security import LoginThrottle, PasswordHasher, TokenService
from app.application.use_cases.identity.authenticate_user import AuthenticateUser
from app.application.use_cases.identity.get_current_user import GetCurrentUser
from app.application.use_cases.identity.refresh_token import RefreshAccessToken
from app.domain.errors import InvalidCredentials

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    tenants: TenantRepository = Depends(get_tenant_repo),
    users: UserRepository = Depends(get_user_repo),
    hasher: PasswordHasher = Depends(get_hasher),
    tokens: TokenService = Depends(get_token_service),
    throttle: LoginThrottle = Depends(get_throttle),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    ip = request.client.host if request.client else "unknown"
    throttle_key = f"{payload.email}:{ip}"
    throttle.check(throttle_key)
    use_case = AuthenticateUser(users, tenants, hasher, tokens, clock)
    try:
        result = await use_case.execute(payload.email, payload.password)
    except InvalidCredentials:
        throttle.record_failure(throttle_key)
        raise
    throttle.reset(throttle_key)
    return ok(
        TokenData(
            access_token=result.tokens.access_token,
            refresh_token=result.tokens.refresh_token,
            expires_in=result.tokens.expires_in,
            user=UserRead.model_validate(result.user),
        )
    )


@router.post("/refresh")
async def refresh(
    payload: RefreshRequest,
    users: UserRepository = Depends(get_user_repo),
    tokens: TokenService = Depends(get_token_service),
) -> dict[str, Any]:
    pair = await RefreshAccessToken(tokens, users).execute(payload.refresh_token)
    return ok(
        {
            "access_token": pair.access_token,
            "refresh_token": pair.refresh_token,
            "token_type": "bearer",
            "expires_in": pair.expires_in,
        }
    )


@router.get("/me")
async def me(
    ctx: RequestContext = Depends(get_current_context),
    users: UserRepository = Depends(get_user_repo),
) -> dict[str, Any]:
    profile = await GetCurrentUser(users).execute(ctx)
    return ok(
        MeRead(
            user=UserRead.model_validate(profile.user),
            brand_ids=list(profile.brand_ids),
            outlet_ids=list(profile.outlet_ids),
        )
    )
