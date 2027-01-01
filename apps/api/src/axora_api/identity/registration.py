"""Verification-first HTTP service. Explicitly injected test delivery only until launch gates."""

import hashlib
import hmac
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Protocol
from urllib.parse import urlsplit

from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from ..errors import ApiError
from .credentials import normalize_email, register_pending_verification
from .passwords import Passwords
from .provisioning import FreePlanUnavailable, ProvisioningConflict
from .session_store import EmailChallenge, consume_email_verification, issue_email_verification


class RetryableDelivery(Exception):
    """Adapter confirms no message was sent; safe to retry once."""


class VerificationDelivery(Protocol):
    def send(self, email: str, challenge: EmailChallenge) -> None:
        """Use challenge ID as delivery idempotency key; never log the token."""
        ...


class RegistrationLimits:
    """Bounded single-process admission; no raw client addresses retained.

    Before multi-worker/public activation use a shared limiter and trusted edge.
    """

    def __init__(self) -> None:
        self._key = secrets.token_bytes(32)
        self._lock = Lock()
        self._slots = BoundedSemaphore(2)
        self._buckets: dict[bytes, tuple[int, int]] = {}

    @contextmanager
    def admit(self, peer: str, email: str | None = None) -> Iterator[None]:
        window = int(monotonic() // 60)
        keys = [("global", 120), ("peer:" + peer, 20)]
        if email is not None:
            keys.append(("email:" + email, 5))
        with self._lock:
            self._buckets = {k: v for k, v in self._buckets.items() if v[0] == window}
            digests = [
                (hmac.digest(self._key, key.encode(), hashlib.sha256), limit) for key, limit in keys
            ]
            if any(self._buckets.get(k, (window, 0))[1] >= n for k, n in digests):
                raise ApiError(429, "RATE_LIMITED", "Try again later.")
            for k, _ in digests:
                self._buckets[k] = (window, self._buckets.get(k, (window, 0))[1] + 1)
        if not self._slots.acquire(blocking=False):
            raise ApiError(429, "RATE_LIMITED", "Try again later.")
        try:
            yield
        finally:
            self._slots.release()


class RegistrationService:
    """Dedicated identity engine, explicit trusted HTTPS origin and test adapter.

    Default application does not construct this service. Never reuse the
    ordinary business engine or enable public deployment before review.
    """

    def __init__(
        self,
        *,
        engine: Engine,
        delivery: VerificationDelivery,
        origin: str,
        terms_version: str,
        region: str,
        currency: str,
    ) -> None:
        parsed = urlsplit(origin)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
            or origin != f"https://{parsed.netloc}"
            or "*" in origin
            or len(origin) > 512
        ):
            raise ValueError("Exact HTTPS origin required")
        if (
            not 1 <= len(terms_version) <= 40
            or not re.fullmatch(r"[A-Z0-9-]{1,10}", region)
            or not re.fullmatch(r"[A-Z]{3}", currency)
        ):
            raise ValueError("Invalid registration policy configuration")
        self.engine = engine
        self.delivery = delivery
        self.origin = origin
        self.terms_version = terms_version
        self.region = region
        self.currency = currency
        self.passwords = Passwords()
        self.limits = RegistrationLimits()

    def _email(self, email: str) -> str:
        try:
            return normalize_email(email)
        except ValueError:
            raise ApiError(422, "VALIDATION_FAILED", "Request validation failed.") from None

    def _send(self, email: str, challenge: EmailChallenge) -> None:
        # Caller has committed. A known-unsent failure may be retried once;
        # ambiguous failures never retry automatically or alter the HTTP acknowledgement.
        for _ in range(2):
            try:
                self.delivery.send(email, challenge)
                return
            except RetryableDelivery:
                continue
            except Exception:
                # No adapter exception, recipient or token in logs/response.
                return

    def register(
        self,
        *,
        peer: str,
        email: str,
        password: SecretStr,
        display_name: str | None,
        terms_version: str,
    ) -> None:
        normalized = self._email(email)
        if terms_version != self.terms_version:
            raise ApiError(400, "INVALID_REQUEST", "Current terms acceptance required.")
        with self.limits.admit(peer, normalized):
            try:
                with self.engine.begin() as conn:
                    pending = register_pending_verification(
                        conn,
                        passwords=self.passwords,
                        email=normalized,
                        password=password,
                        display_name=display_name,
                        terms_version=terms_version,
                        current_terms_version=self.terms_version,
                        region=self.region,
                        currency=self.currency,
                    )
            except ProvisioningConflict:
                return
            except FreePlanUnavailable, SQLAlchemyError:
                raise ApiError(
                    503, "TEMPORARILY_UNAVAILABLE", "Registration unavailable."
                ) from None
            self._send(normalized, pending.verification)

    def resend(self, *, peer: str, email: str) -> None:
        normalized = self._email(email)
        with self.limits.admit(peer, normalized):
            try:
                with self.engine.begin() as conn:
                    user = conn.execute(
                        text("""
                        SELECT id FROM iam.users WHERE email_normalized=:email
                          AND status='ACTIVE' AND email_verified_at IS NULL FOR UPDATE
                    """),
                        {"email": normalized},
                    ).scalar_one_or_none()
                    challenge = None
                    if user is not None:
                        recent = conn.execute(
                            text("""
                            SELECT EXISTS (SELECT 1 FROM iam.auth_challenges WHERE user_id=:user
                              AND purpose='EMAIL_VERIFY'
                              AND created_at > clock_timestamp()-interval '60 seconds')
                        """),
                            {"user": user},
                        ).scalar_one()
                        if not recent:
                            challenge = issue_email_verification(conn, user_id=user)
            except SQLAlchemyError:
                raise ApiError(
                    503, "TEMPORARILY_UNAVAILABLE", "Verification unavailable."
                ) from None
            if challenge is not None:
                self._send(normalized, challenge)

    def verify(self, *, peer: str, token: SecretStr) -> None:
        with self.limits.admit(peer):
            try:
                with self.engine.begin() as conn:
                    verified = consume_email_verification(conn, token=token)
            except SQLAlchemyError:
                raise ApiError(
                    503, "TEMPORARILY_UNAVAILABLE", "Verification unavailable."
                ) from None
            if not verified:
                raise ApiError(400, "INVALID_REQUEST", "Invalid or expired verification challenge.")
