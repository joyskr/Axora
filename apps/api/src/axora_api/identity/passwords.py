"""Bounded Argon2id password hashing, with no plaintext or credential logging."""

import secrets

from argon2 import PasswordHasher, Type, extract_parameters
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import SecretStr


class Passwords:
    def __init__(self) -> None:
        # Explicit RFC 9106 low-memory parameters, not library-dependent defaults.
        self._hasher = PasswordHasher(
            time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16, type=Type.ID
        )
        # Per-process random dummy: missing/invalid hashes still take a KDF operation.
        self._dummy = self._hasher.hash(secrets.token_urlsafe(32))

    def hash_new(self, password: SecretStr) -> SecretStr:
        raw = password.get_secret_value()
        if not 12 <= len(raw) <= 256:
            raise ValueError("Password must contain 12–256 characters")
        return SecretStr(self._hasher.hash(raw))

    @staticmethod
    def _supported(encoded: str) -> bool:
        # Reject unsupported/corrupted or unexpectedly costly hashes before Argon2 runs.
        if len(encoded) > 512 or not encoded.startswith("$argon2id$"):
            return False
        try:
            params = extract_parameters(encoded)
        except InvalidHashError, ValueError:
            return False
        return (
            params.type == Type.ID
            and params.version == 19
            and 19456 <= params.memory_cost <= 65536
            and 2 <= params.time_cost <= 3
            and 1 <= params.parallelism <= 4
            and 16 <= params.salt_len <= 32
            and 16 <= params.hash_len <= 32
        )

    def verify(self, password: SecretStr, stored: str | None) -> bool:
        raw = password.get_secret_value()
        valid_input = 1 <= len(raw) <= 256
        supported = stored is not None and self._supported(stored)
        target = stored if supported and stored is not None else self._dummy
        try:
            verified = self._hasher.verify(target, raw if valid_input else "invalid-input")
        except VerificationError, InvalidHashError:
            return False
        return valid_input and supported and verified

    def needs_rehash(self, stored: str) -> bool:
        # Invoke only after successful verification. This never runs the KDF.
        return self._supported(stored) and self._hasher.check_needs_rehash(stored)
