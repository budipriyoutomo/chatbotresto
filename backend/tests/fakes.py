"""In-memory fakes for application-layer unit tests (no I/O, no DB)."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.ports.security import TokenClaims, TokenPair
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.entities.user import User
from app.domain.errors import RateLimitExceeded, TokenInvalid


class FakeClock:
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 7, 22, 9, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now


class FakeHasher:
    def hash(self, password: str) -> str:
        return f"hashed::{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == f"hashed::{password}"


class FakeTokenService:
    def __init__(self) -> None:
        self._tokens: dict[str, tuple[str, TokenClaims]] = {}
        self._counter = itertools.count()

    def _mint(self, kind: str, claims: TokenClaims) -> str:
        token = f"{kind}-{next(self._counter)}"
        self._tokens[token] = (kind, claims)
        return token

    def issue_pair(self, claims: TokenClaims) -> TokenPair:
        return TokenPair(
            access_token=self._mint("access", claims),
            refresh_token=self._mint("refresh", claims),
            expires_in=3600,
        )

    def decode_access(self, token: str) -> TokenClaims:
        return self._decode("access", token)

    def decode_refresh(self, token: str) -> TokenClaims:
        return self._decode("refresh", token)

    def _decode(self, expected: str, token: str) -> TokenClaims:
        entry = self._tokens.get(token)
        if entry is None or entry[0] != expected:
            raise TokenInvalid("bad token")
        return entry[1]


class FakeLoginThrottle:
    def __init__(self, limit: int = 5) -> None:
        self._failures: dict[str, int] = {}
        self._limit = limit

    def check(self, key: str) -> None:
        if self._failures.get(key, 0) >= self._limit:
            raise RateLimitExceeded("too many login attempts")

    def record_failure(self, key: str) -> None:
        self._failures[key] = self._failures.get(key, 0) + 1

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


class FakeUserRepository:
    def __init__(self, users: list[User] | None = None) -> None:
        self._by_id: dict[UUID, User] = {}
        self.brand_assignments: dict[UUID, set[UUID]] = {}
        self.outlet_assignments: dict[UUID, set[UUID]] = {}
        for user in users or []:
            self._by_id[user.id] = user

    async def add(self, user: User) -> User:
        self._by_id[user.id] = user
        return user

    async def get(self, user_id: UUID) -> User | None:
        return self._by_id.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self._by_id.values() if u.email == email), None)

    async def touch_last_login(self, user_id: UUID, when: datetime) -> None:
        user = self._by_id.get(user_id)
        if user is not None:
            user.last_login_at = when

    async def brand_ids_for(self, user_id: UUID) -> frozenset[UUID]:
        return frozenset(self.brand_assignments.get(user_id, set()))

    async def outlet_ids_for(self, user_id: UUID) -> frozenset[UUID]:
        return frozenset(self.outlet_assignments.get(user_id, set()))


class FakeTenantRepository:
    def __init__(self, tenants: list[Tenant] | None = None) -> None:
        self._by_id: dict[UUID, Tenant] = {t.id: t for t in tenants or []}

    async def add(self, tenant: Tenant) -> Tenant:
        self._by_id[tenant.id] = tenant
        return tenant

    async def get(self, tenant_id: UUID) -> Tenant | None:
        t = self._by_id.get(tenant_id)
        return t if t is not None and t.deleted_at is None else None

    async def get_by_slug(self, slug: str) -> Tenant | None:
        return next(
            (t for t in self._by_id.values() if t.slug == slug and t.deleted_at is None), None
        )

    async def list(self, limit: int, offset: int) -> tuple[list[Tenant], int]:
        rows = [t for t in self._by_id.values() if t.deleted_at is None]
        return rows[offset : offset + limit], len(rows)

    async def update(self, tenant: Tenant) -> Tenant:
        self._by_id[tenant.id] = tenant
        return tenant


class FakeBrandRepository:
    def __init__(self, brands: list[Brand] | None = None) -> None:
        self._by_id: dict[UUID, Brand] = {b.id: b for b in brands or []}

    async def add(self, brand: Brand) -> Brand:
        self._by_id[brand.id] = brand
        return brand

    async def get(self, tenant_id: UUID, brand_id: UUID) -> Brand | None:
        b = self._by_id.get(brand_id)
        if b is None or b.deleted_at is not None or b.tenant_id != tenant_id:
            return None
        return b

    async def get_by_id(self, brand_id: UUID) -> Brand | None:
        b = self._by_id.get(brand_id)
        return b if b is not None and b.deleted_at is None else None

    async def get_by_slug(self, tenant_id: UUID, slug: str) -> Brand | None:
        return next(
            (
                b
                for b in self._by_id.values()
                if b.tenant_id == tenant_id and b.slug == slug and b.deleted_at is None
            ),
            None,
        )

    async def list(self, tenant_id: UUID, limit: int, offset: int) -> tuple[list[Brand], int]:
        rows = [
            b for b in self._by_id.values() if b.tenant_id == tenant_id and b.deleted_at is None
        ]
        return rows[offset : offset + limit], len(rows)

    async def update(self, tenant_id: UUID, brand: Brand) -> Brand:
        self._by_id[brand.id] = brand
        return brand


class FakeOutletRepository:
    def __init__(self, outlets: list[Outlet] | None = None) -> None:
        self._by_id: dict[UUID, Outlet] = {o.id: o for o in outlets or []}

    async def add(self, outlet: Outlet) -> Outlet:
        self._by_id[outlet.id] = outlet
        return outlet

    async def get(self, tenant_id: UUID, outlet_id: UUID) -> Outlet | None:
        o = self._by_id.get(outlet_id)
        if o is None or o.deleted_at is not None or o.tenant_id != tenant_id:
            return None
        return o

    async def get_by_id(self, outlet_id: UUID) -> Outlet | None:
        o = self._by_id.get(outlet_id)
        return o if o is not None and o.deleted_at is None else None

    async def get_by_slug(self, brand_id: UUID, slug: str) -> Outlet | None:
        return next(
            (
                o
                for o in self._by_id.values()
                if o.brand_id == brand_id and o.slug == slug and o.deleted_at is None
            ),
            None,
        )

    async def list(
        self, tenant_id: UUID, brand_id: UUID | None, limit: int, offset: int
    ) -> tuple[list[Outlet], int]:
        rows = [
            o
            for o in self._by_id.values()
            if o.tenant_id == tenant_id
            and o.deleted_at is None
            and (brand_id is None or o.brand_id == brand_id)
        ]
        return rows[offset : offset + limit], len(rows)

    async def update(self, tenant_id: UUID, outlet: Outlet) -> Outlet:
        self._by_id[outlet.id] = outlet
        return outlet


def make_tenant(slug: str = "grup-resto", **kw: object) -> Tenant:
    return Tenant(id=kw.pop("id", uuid4()), name=kw.pop("name", "Grup Resto"), slug=slug, **kw)  # type: ignore[arg-type]
