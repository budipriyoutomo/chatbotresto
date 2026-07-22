"""FastAPI application entrypoint — wires lifespan, error handlers, and routers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.deps import build_container
from app.api.errors import register_error_handlers
from app.api.routers import auth, brands, health, outlets, tenants
from app.infrastructure.config import get_settings

API_V1 = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.container = build_container(get_settings())
    try:
        yield
    finally:
        await app.state.container.engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="AI Chatbot Restaurant API", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router, prefix=API_V1)
    app.include_router(tenants.router, prefix=API_V1)
    app.include_router(brands.router, prefix=API_V1)
    app.include_router(outlets.router, prefix=API_V1)
    return app


app = create_app()
