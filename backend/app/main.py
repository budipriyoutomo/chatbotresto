"""FastAPI application entrypoint — wires lifespan, error handlers, and routers."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.api.audit import register_audit_middleware
from app.api.deps import build_container
from app.api.errors import register_error_handlers
from app.api.routers import (
    analytics,
    auth,
    brands,
    conversations,
    faqs,
    health,
    menus,
    outlets,
    promotions,
    tenants,
    users,
    webhooks,
    whatsapp_instances,
)
from app.infrastructure.config import get_settings
from app.infrastructure.observability.logging import configure_logging

API_V1 = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    # First thing, so even container construction failures land in the structured log (E7-S1).
    configure_logging(settings.log_level, json_output=settings.log_format.lower() == "json")
    app.state.container = build_container(settings)
    container = app.state.container
    background = [
        asyncio.create_task(container.stale_instance_monitor.run_forever()),
        asyncio.create_task(container.retention_task.run_forever()),
    ]
    try:
        yield
    finally:
        for task in background:
            task.cancel()
        for task in background:
            with suppress(asyncio.CancelledError):
                await task
        if container.whatsapp is not None:
            await container.whatsapp.aclose()
        if container.ai is not None:
            await container.ai.aclose()
        await container.engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="AI Chatbot Restaurant API", lifespan=lifespan)
    register_error_handlers(app)
    register_audit_middleware(app)
    app.include_router(health.router)
    app.include_router(auth.router, prefix=API_V1)
    app.include_router(tenants.router, prefix=API_V1)
    app.include_router(brands.router, prefix=API_V1)
    app.include_router(outlets.router, prefix=API_V1)
    app.include_router(menus.router, prefix=API_V1)
    app.include_router(faqs.router, prefix=API_V1)
    app.include_router(promotions.router, prefix=API_V1)
    app.include_router(users.router, prefix=API_V1)
    app.include_router(conversations.router, prefix=API_V1)
    app.include_router(analytics.router, prefix=API_V1)
    app.include_router(whatsapp_instances.router, prefix=API_V1)
    app.include_router(webhooks.router, prefix=API_V1)
    return app


app = create_app()
