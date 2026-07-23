"""Domain-level exception hierarchy. API layer maps these to the error envelope (07 §1)."""


class DomainError(Exception):
    """Base class for all domain/application errors."""


class DomainValidationError(DomainError):
    """A business/invariant rule was violated (maps to 400)."""


class EntityNotFound(DomainError):
    """Requested entity does not exist (maps to 404)."""


class ScopeViolation(DomainError):
    """Entity exists but lies outside the caller's tenant/brand/outlet scope.

    Maps to 404 — never 403 — so the existence of another tenant's data cannot leak
    (07-API-Specification.md §1, AGENTS.md §10).
    """


class PermissionDenied(DomainError):
    """The caller's role may not perform this action at all (maps to 403)."""


class ResourceConflict(DomainError):
    """A uniqueness constraint would be violated, e.g. duplicate slug (maps to 409)."""


class InvalidCredentials(DomainError):
    """Login failed — wrong email/password or inactive account (maps to 401, generic message)."""


class TokenInvalid(DomainError):
    """A JWT is malformed, has a wrong signature, or is the wrong token type (maps to 401)."""


class TokenExpired(DomainError):
    """A JWT is well-formed but past its expiry (maps to 401)."""


class RateLimitExceeded(DomainError):
    """Too many attempts within the window (maps to 429)."""


class TenantSuspended(DomainError):
    """The caller's tenant is suspended; access is denied (maps to 403)."""
