"""Cryptographically random secrets for per-instance webhook verification (07 §7)."""

from __future__ import annotations

import secrets

_DEFAULT_BYTES = 32


class UrlSafeSecretGenerator:
    def __init__(self, nbytes: int = _DEFAULT_BYTES) -> None:
        self._nbytes = nbytes

    def generate(self) -> str:
        return secrets.token_urlsafe(self._nbytes)
