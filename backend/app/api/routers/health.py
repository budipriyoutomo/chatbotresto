"""Liveness endpoint (docs/09 §6). No auth, no DB dependency at MVP."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.schemas.common import ok

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, Any]:
    return ok({"status": "ok"})
