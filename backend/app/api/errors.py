"""Map domain/application errors to the API error envelope (07 §1, AGENTS.md §4)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.errors import (
    DomainError,
    DomainValidationError,
    EntityNotFound,
    InvalidCredentials,
    PermissionDenied,
    RateLimitExceeded,
    ResourceConflict,
    ScopeViolation,
    TenantSuspended,
    TokenExpired,
    TokenInvalid,
)

# Scope violations deliberately surface as 404 RESOURCE_NOT_FOUND so a tenant's data cannot leak.
_ERROR_MAP: dict[type[DomainError], tuple[int, str]] = {
    InvalidCredentials: (401, "AUTH_INVALID_CREDENTIALS"),
    TokenExpired: (401, "AUTH_TOKEN_EXPIRED"),
    TokenInvalid: (401, "AUTH_TOKEN_INVALID"),
    PermissionDenied: (403, "PERMISSION_DENIED"),
    TenantSuspended: (403, "TENANT_SUSPENDED"),
    EntityNotFound: (404, "RESOURCE_NOT_FOUND"),
    ScopeViolation: (404, "RESOURCE_NOT_FOUND"),
    ResourceConflict: (409, "RESOURCE_CONFLICT"),
    DomainValidationError: (400, "VALIDATION_ERROR"),
    RateLimitExceeded: (429, "RATE_LIMIT_EXCEEDED"),
}


def _envelope(code: str, message: str, details: list[Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or []}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_handler(_request: Request, exc: DomainError) -> JSONResponse:
        status, code = _ERROR_MAP.get(type(exc), (500, "INTERNAL_ERROR"))
        # Never echo an unmapped internal error message to the client.
        message = str(exc) if status != 500 else "internal error"
        return JSONResponse(status_code=status, content=_envelope(code, message))

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()]
        return JSONResponse(
            status_code=422,
            content=_envelope("VALIDATION_ERROR", "request validation failed", details),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=500, content=_envelope("INTERNAL_ERROR", "internal error"))
