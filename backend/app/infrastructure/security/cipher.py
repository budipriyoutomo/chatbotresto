"""Symmetric encryption for secrets stored in the database (03 §8, 06 §3.5).

Encryption is a persistence detail: entities carry the plaintext ``wuzapi_token`` and the
repository wraps/unwraps it on the way in and out. Nothing in domain/application imports this.
"""

from __future__ import annotations

from typing import Protocol

from cryptography.fernet import Fernet, InvalidToken


class Cipher(Protocol):
    def encrypt(self, plaintext: str) -> str: ...
    def decrypt(self, ciphertext: str) -> str: ...


class FernetCipher:
    """AES-128-CBC + HMAC via Fernet, keyed by ``ENCRYPTION_KEY`` (urlsafe base64, 32 bytes)."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as exc:  # wrong key, or a row written before encryption existed
            raise ValueError("stored secret could not be decrypted") from exc


class UnconfiguredCipher:
    """Stand-in used when ``ENCRYPTION_KEY`` is unset so the app still boots.

    Raises on first use rather than silently storing plaintext — a misconfigured deployment
    must fail loudly on the WhatsApp endpoints, not leak tokens into the database.
    """

    def encrypt(self, plaintext: str) -> str:
        raise RuntimeError("ENCRYPTION_KEY is not configured")

    def decrypt(self, ciphertext: str) -> str:
        raise RuntimeError("ENCRYPTION_KEY is not configured")


def build_cipher(key: str) -> Cipher:
    return FernetCipher(key) if key else UnconfiguredCipher()


def generate_key() -> str:
    """Generate a value suitable for ``ENCRYPTION_KEY`` (used by ops/docs, not at runtime)."""
    return Fernet.generate_key().decode()
