"""Integration fixtures — a real Postgres via testcontainers (05 §5, 11 §5).

Skips the whole module when Docker/Postgres is unavailable so the local unit gate stays green;
these run in CI where Docker is present.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infrastructure.db.models import Base


@pytest.fixture(scope="session")
def postgres_url() -> str:
    try:
        from testcontainers.postgres import PostgresContainer

        container = PostgresContainer("pgvector/pgvector:pg16")
        container.start()
    except Exception as exc:  # noqa: BLE001 - any startup failure means "no Docker here"
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    host = container.get_container_host_ip()
    port = container.get_exposed_port(5432)
    user = container.username
    password = container.password
    db = container.dbname
    url = f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}"
    try:
        yield url
    finally:
        container.stop()


@pytest.fixture
async def db_session(postgres_url: str) -> AsyncIterator[object]:
    engine = create_async_engine(postgres_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            yield session
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@pytest.fixture
async def db_session_factory(postgres_url: str) -> AsyncIterator[object]:
    """Session *factory* for components that open their own session (e.g. background tasks)."""
    engine = create_async_engine(postgres_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()
