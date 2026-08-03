"""Audit trail for operator write actions (15 §4).

MVP records this as a structured log line rather than an ``audit_logs`` table (06 §6 defers the
table to Fase 2). One line per write attempt, carrying who, when, what, and from which role and
tenant.

Implemented as middleware, deliberately. Per-endpoint decoration is the pattern 15 §3 warns
about: a new endpoint that forgets it is silently unaudited. Sitting in the request path means
a route cannot opt out by omission.

**Failed writes are audited too.** A rejected attempt to reach another tenant's data is more
interesting than a successful one, so the status code is recorded rather than used as a filter.

What never enters the line: request bodies. They carry passwords, catalog text, and customer
data — identifiers and the outcome are enough to answer "who changed what, when" (AGENTS §7 #6).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from app.application.context import RequestContext

logger = logging.getLogger("app.audit")

WRITE_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})

# The webhook is machine traffic authenticated by a per-instance secret, not an operator
# action; it has its own logging and would otherwise drown the audit trail.
EXCLUDED_PATH_PREFIXES = ("/api/v1/webhooks",)


def register_audit_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def audit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if _is_auditable(request):
            _record(request, response)
        return response


def _is_auditable(request: Request) -> bool:
    if request.method not in WRITE_METHODS:
        return False
    return not request.url.path.startswith(EXCLUDED_PATH_PREFIXES)


def _record(request: Request, response: Response) -> None:
    # Set by get_current_context once the token is verified; absent when auth itself failed,
    # which is still worth a line — an unauthenticated write attempt is a signal.
    ctx: RequestContext | None = getattr(request.state, "auth", None)
    logger.info(
        "audit action=%s path=%s status=%s user_id=%s role=%s tenant_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        ctx.user_id if ctx else "anonymous",
        ctx.role.value if ctx else "-",
        ctx.tenant_id if ctx and ctx.tenant_id else "-",
    )
