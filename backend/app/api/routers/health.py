"""Health endpoint (09 §6). No auth — the orchestrator probes it before any token exists.

Since E7-S1 the probe touches the database: a container that answers 200 with a dead DB stays
in the load balancer and keeps taking traffic, which is exactly the failure this is meant to
catch. The reason for a failure goes to the log, never to the unauthenticated response body
(AGENTS §10 #6).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_db_probe
from app.api.schemas.common import ok

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)

DbProbe = Callable[[], Awaitable[None]]


@router.get("/healthz")
async def healthz(response: Response, probe: DbProbe = Depends(get_db_probe)) -> dict[str, Any]:
    try:
        await probe()
    except Exception:
        logger.exception("healthz: database probe failed")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ok({"status": "degraded", "database": "unavailable"})
    return ok({"status": "ok", "database": "ok"})
