"""E6-S1: secret encryption at rest (03 §8) and webhook secret generation."""

import pytest

from app.infrastructure.security.cipher import (
    FernetCipher,
    UnconfiguredCipher,
    build_cipher,
    generate_key,
)
from app.infrastructure.security.secret_generator import UrlSafeSecretGenerator


class TestFernetCipher:
    def test_round_trip(self) -> None:
        cipher = FernetCipher(generate_key())
        assert cipher.decrypt(cipher.encrypt("wuzapi-token")) == "wuzapi-token"

    def test_ciphertext_does_not_contain_the_plaintext(self) -> None:
        cipher = FernetCipher(generate_key())
        assert "wuzapi-token" not in cipher.encrypt("wuzapi-token")

    def test_same_plaintext_encrypts_differently_each_time(self) -> None:
        cipher = FernetCipher(generate_key())
        assert cipher.encrypt("same") != cipher.encrypt("same")

    def test_wrong_key_cannot_decrypt(self) -> None:
        ciphertext = FernetCipher(generate_key()).encrypt("secret")
        with pytest.raises(ValueError):
            FernetCipher(generate_key()).decrypt(ciphertext)


class TestBuildCipher:
    def test_configured_key_yields_a_working_cipher(self) -> None:
        assert isinstance(build_cipher(generate_key()), FernetCipher)

    def test_missing_key_yields_a_cipher_that_refuses_to_store_plaintext(self) -> None:
        cipher = build_cipher("")
        assert isinstance(cipher, UnconfiguredCipher)
        with pytest.raises(RuntimeError):
            cipher.encrypt("token")
        with pytest.raises(RuntimeError):
            cipher.decrypt("token")


class TestUrlSafeSecretGenerator:
    def test_generates_distinct_non_trivial_secrets(self) -> None:
        gen = UrlSafeSecretGenerator()
        first, second = gen.generate(), gen.generate()
        assert first != second
        assert len(first) >= 32
