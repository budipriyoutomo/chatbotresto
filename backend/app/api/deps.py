"""Dependency injection: settings, DB session, repositories, and the authenticated context."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    OutletRepository,
    TenantRepository,
    UserRepository,
)
from app.application.ports.security import LoginThrottle, PasswordHasher, TokenService
from app.domain.errors import TokenInvalid
from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository
from app.infrastructure.db.repositories.user_repository import SqlAlchemyUserRepository
from app.infrastructure.db.session import create_engine, create_session_factory, session_scope
from app.infrastructure.security.login_throttle import InMemoryLoginThrottle
from app.infrastructure.security.password_hasher import Argon2PasswordHasher
from app.infrastructure.security.token_service import JwtTokenService


@dataclass
class Container:
    """Process-wide singletons wired at startup and stored on ``app.state.container``."""

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    hasher: PasswordHasher
    tokens: TokenService
    throttle: LoginThrottle
    clock: Clock


def build_container(settings: Settings) -> Container:
    engine = create_engine(settings)
    return Container(
        settings=settings,
        engine=engine,
        session_factory=create_session_factory(engine),
        hasher=Argon2PasswordHasher(),
        tokens=JwtTokenService(
            secret_key=settings.secret_key,
            algorithm=settings.jwt_algorithm,
            access_expire_minutes=settings.access_token_expire_minutes,
            refresh_expire_days=settings.refresh_token_expire_days,
        ),
        throttle=InMemoryLoginThrottle(
            max_failures=settings.login_max_failures,
            window_seconds=settings.login_window_seconds,
        ),
        clock=SystemClock(),
    )


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


def get_settings_dep() -> Settings:
    return get_settings()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async for session in session_scope(get_container(request).session_factory):
        yield session


def get_clock(request: Request) -> Clock:
    return get_container(request).clock


def get_hasher(request: Request) -> PasswordHasher:
    return get_container(request).hasher


def get_token_service(request: Request) -> TokenService:
    return get_container(request).tokens


def get_throttle(request: Request) -> LoginThrottle:
    return get_container(request).throttle


def get_tenant_repo(session: AsyncSession = Depends(get_session)) -> TenantRepository:
    return SqlAlchemyTenantRepository(session)


def get_brand_repo(session: AsyncSession = Depends(get_session)) -> BrandRepository:
    return SqlAlchemyBrandRepository(session)


def get_outlet_repo(session: AsyncSession = Depends(get_session)) -> OutletRepository:
    return SqlAlchemyOutletRepository(session)


def get_user_repo(session: AsyncSession = Depends(get_session)) -> UserRepository:
    return SqlAlchemyUserRepository(session)


async def get_current_context(
    request: Request,
    tokens: TokenService = Depends(get_token_service),
    users: UserRepository = Depends(get_user_repo),
) -> RequestContext:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise TokenInvalid("missing bearer token")
    claims = tokens.decode_access(token)
    user = await users.get(claims.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise TokenInvalid("user no longer valid")
    return RequestContext(
        user_id=user.id,
        role=user.role,
        tenant_id=user.tenant_id,
        brand_ids=await users.brand_ids_for(user.id),
        outlet_ids=await users.outlet_ids_for(user.id),
    )
