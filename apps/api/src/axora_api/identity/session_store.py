"""Trusted identity-domain session and email challenge persistence.

No HTTP routes, JWT signing, password verification, email delivery or MFA bypass.
Call only from a trusted identity transaction, never from client-provided identity.
Commit replay revocation before returning a failed authentication response.
"""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, cast
from uuid import UUID, uuid7

from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Connection

_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
_FAMILY_LIFETIME = timedelta(days=30)
_EMAIL_LIFETIME = timedelta(minutes=15)


@dataclass(frozen=True)
class SessionCredentials:
    user_id: UUID
    session_id: UUID
    family_id: UUID
    family_expires_at: datetime
    refresh: SecretStr
    csrf: SecretStr


@dataclass(frozen=True)
class RotationResult:
    status: Literal["ROTATED", "DENIED", "REPLAY_REVOKED"]
    credentials: SessionCredentials | None = None


@dataclass(frozen=True)
class EmailChallenge:
    challenge_id: UUID
    token: SecretStr
    expires_at: datetime


def _require_transaction(connection: Connection) -> None:
    if not connection.in_transaction():
        raise RuntimeError("Identity operation requires a caller-owned transaction")


def _now(connection: Connection) -> datetime:
    # Database wall clock after locking, not transaction-start time.
    return cast(datetime, connection.execute(text("SELECT clock_timestamp()")).scalar_one())


def _secret() -> SecretStr:
    return SecretStr(secrets.token_urlsafe(32))


def _digest(value: SecretStr) -> str | None:
    raw = value.get_secret_value()
    if len(raw) != 43 or not _TOKEN.fullmatch(raw):
        return None
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _lock_user(connection: Connection, user_id: UUID) -> bool:
    _require_transaction(connection)
    return (
        connection.execute(
            text("SELECT id FROM iam.users WHERE id=:id FOR UPDATE"), {"id": user_id}
        ).scalar_one_or_none()
        is not None
    )


def _ordinary_verified_user(connection: Connection, user_id: UUID) -> bool:
    # Early milestone: staff or anyone with configured MFA cannot be issued or
    # rotated into an ordinary session. Full MFA/permission flow comes later.
    return bool(
        connection.execute(
            text("""
            SELECT EXISTS (
              SELECT 1 FROM iam.users u
              WHERE u.id=:id AND u.status='ACTIVE' AND u.email_verified_at IS NOT NULL
                AND NOT EXISTS (SELECT 1 FROM iam.mfa_factors f
                    WHERE f.user_id=u.id AND f.revoked_at IS NULL AND f.verified_at IS NOT NULL)
                AND NOT EXISTS (SELECT 1 FROM iam.user_roles r
                    WHERE r.user_id=u.id AND r.role_code NOT IN ('REGISTERED_USER','GUEST'))
            )
            """),
            {"id": user_id},
        ).scalar_one()
    )


def _insert_session(
    connection: Connection,
    user_id: UUID,
    family_id: UUID,
    deadline: datetime,
    now: datetime,
    mfa_verified_at: datetime | None = None,
) -> SessionCredentials:
    session_id = uuid7()
    refresh, csrf = _secret(), _secret()
    connection.execute(
        text("""
        INSERT INTO iam.sessions(id,user_id,family_id,refresh_token_hash,csrf_token_hash,
            family_expires_at,expires_at,created_at,mfa_verified_at)
        VALUES (:id,:user,:family,:refresh,:csrf,:deadline,:deadline,:now,:mfa)
        """),
        {
            "id": session_id,
            "user": user_id,
            "family": family_id,
            "refresh": _digest(refresh),
            "csrf": _digest(csrf),
            "deadline": deadline,
            "now": now,
            "mfa": mfa_verified_at,
        },
    )
    return SessionCredentials(user_id, session_id, family_id, deadline, refresh, csrf)


def start_verified_ordinary_session(
    connection: Connection, *, authenticated_user_id: UUID
) -> SessionCredentials | None:
    """Caller must already have verified password/identity; not a login by UUID."""
    if not _lock_user(connection, authenticated_user_id) or not _ordinary_verified_user(
        connection, authenticated_user_id
    ):
        return None
    now = _now(connection)
    return _insert_session(connection, authenticated_user_id, uuid7(), now + _FAMILY_LIFETIME, now)


def rotate_ordinary_session(
    connection: Connection,
    *,
    refresh: SecretStr,
    csrf_cookie: SecretStr,
    csrf_header: SecretStr,
) -> RotationResult:
    """Caller must validate trusted Origin before invoking. One writer per user.

    Return replay as a result, not an exception, so caller commits revocation.
    A wrong CSRF binding cannot trigger revocation or rotation.
    """
    _require_transaction(connection)
    refresh_hash, cookie_hash, header_hash = (
        _digest(refresh),
        _digest(csrf_cookie),
        _digest(csrf_header),
    )
    if (
        not refresh_hash
        or not cookie_hash
        or not header_hash
        or not hmac.compare_digest(cookie_hash, header_hash)
    ):
        return RotationResult("DENIED")
    user_id = connection.execute(
        text("SELECT user_id FROM iam.sessions WHERE refresh_token_hash=:hash"),
        {"hash": refresh_hash},
    ).scalar_one_or_none()
    if user_id is None or not _lock_user(connection, user_id):
        return RotationResult("DENIED")
    row = (
        connection.execute(
            text("""
            SELECT id,family_id,csrf_token_hash,family_expires_at,expires_at,revoked_at,rotated_at,
                mfa_verified_at
            FROM iam.sessions WHERE user_id=:user AND refresh_token_hash=:hash FOR UPDATE
            """),
            {"user": user_id, "hash": refresh_hash},
        )
        .mappings()
        .one_or_none()
    )
    if row is None or not hmac.compare_digest(row["csrf_token_hash"], cookie_hash):
        return RotationResult("DENIED")
    now = _now(connection)
    if row["family_expires_at"] <= now or row["revoked_at"] is not None:
        return RotationResult("DENIED")
    if row["rotated_at"] is not None:
        connection.execute(
            text("""
            UPDATE iam.sessions SET revoked_at=:now WHERE user_id=:user AND family_id=:family
              AND revoked_at IS NULL
            """),
            {"now": now, "user": user_id, "family": row["family_id"]},
        )
        return RotationResult("REPLAY_REVOKED")
    if row["expires_at"] <= now or not is_active_browser_session(
        connection, user_id=user_id, session_id=row["id"]
    ):
        return RotationResult("DENIED")
    connection.execute(
        text("UPDATE iam.sessions SET rotated_at=:now WHERE id=:id"),
        {"now": now, "id": row["id"]},
    )
    new = _insert_session(
        connection, user_id, row["family_id"], row["family_expires_at"], now, row["mfa_verified_at"]
    )
    return RotationResult("ROTATED", new)


def revoke_own_family(connection: Connection, *, user_id: UUID, session_id: UUID) -> bool:
    """Caller authenticates actor and checks CSRF. No cross-user family revocation."""
    if not _lock_user(connection, user_id):
        return False
    family_id = connection.execute(
        text("SELECT family_id FROM iam.sessions WHERE user_id=:user AND id=:id"),
        {"user": user_id, "id": session_id},
    ).scalar_one_or_none()
    if family_id is None:
        return False
    connection.execute(
        text("""
        UPDATE iam.sessions SET revoked_at=clock_timestamp()
        WHERE user_id=:user AND family_id=:family AND revoked_at IS NULL
        """),
        {"user": user_id, "family": family_id},
    )
    return True


def is_active_ordinary_session(connection: Connection, *, user_id: UUID, session_id: UUID) -> bool:
    """For a future verified JWT subject/session ID, not an authentication method."""
    _require_transaction(connection)
    return bool(
        connection.execute(
            text("""
            SELECT EXISTS (SELECT 1 FROM iam.sessions s JOIN iam.users u ON u.id=s.user_id
              WHERE s.id=:id AND s.user_id=:user AND u.status='ACTIVE'
              AND u.email_verified_at IS NOT NULL AND s.mfa_verified_at IS NULL
              AND s.revoked_at IS NULL AND s.rotated_at IS NULL
              AND s.expires_at>clock_timestamp() AND s.family_expires_at>clock_timestamp()
              AND NOT EXISTS (SELECT 1 FROM iam.mfa_factors f
                  WHERE f.user_id=u.id AND f.revoked_at IS NULL AND f.verified_at IS NOT NULL)
              AND NOT EXISTS (SELECT 1 FROM iam.user_roles r
                  WHERE r.user_id=u.id AND r.role_code NOT IN ('REGISTERED_USER','GUEST')))
            """),
            {"id": session_id, "user": user_id},
        ).scalar_one()
    )


def issue_email_verification(connection: Connection, *, user_id: UUID) -> EmailChallenge | None:
    """Trusted registration/resend caller; email delivery and rate limits are separate."""
    if not _lock_user(connection, user_id):
        return None
    eligible = connection.execute(
        text("SELECT status='ACTIVE' AND email_verified_at IS NULL FROM iam.users WHERE id=:id"),
        {"id": user_id},
    ).scalar_one()
    if not eligible:
        return None
    now = _now(connection)
    challenge_id, raw = uuid7(), _secret()
    connection.execute(
        text("""
        UPDATE iam.auth_challenges SET consumed_at=:now WHERE user_id=:user
          AND purpose='EMAIL_VERIFY' AND consumed_at IS NULL
        """),
        {"now": now, "user": user_id},
    )
    connection.execute(
        text("""
        INSERT INTO iam.auth_challenges(id,user_id,purpose,secret_hash,expires_at,created_at)
        VALUES (:id,:user,'EMAIL_VERIFY',:hash,:expires,:now)
        """),
        {
            "id": challenge_id,
            "user": user_id,
            "hash": _digest(raw),
            "expires": now + _EMAIL_LIFETIME,
            "now": now,
        },
    )
    return EmailChallenge(
        challenge_id,
        SecretStr(f"{challenge_id}.{raw.get_secret_value()}"),
        now + _EMAIL_LIFETIME,
    )


def consume_email_verification(connection: Connection, *, token: SecretStr) -> bool:
    """Single-use verification; never issues a session or resets a password."""
    _require_transaction(connection)
    raw = token.get_secret_value()
    if len(raw) != 80 or raw[36] != ".":
        return False
    try:
        challenge_id = UUID(raw[:36])
    except ValueError:
        return False
    digest = _digest(SecretStr(raw[37:]))
    if digest is None or challenge_id.version != 7:
        return False
    user_id = connection.execute(
        text("SELECT user_id FROM iam.auth_challenges WHERE id=:id AND purpose='EMAIL_VERIFY'"),
        {"id": challenge_id},
    ).scalar_one_or_none()
    if user_id is None or not _lock_user(connection, user_id):
        return False
    row = (
        connection.execute(
            text("""
            SELECT c.secret_hash,c.expires_at,c.consumed_at,u.status,u.email_verified_at
            FROM iam.auth_challenges c JOIN iam.users u ON u.id=c.user_id
            WHERE c.id=:id AND c.user_id=:user AND c.purpose='EMAIL_VERIFY' FOR UPDATE OF c
            """),
            {"id": challenge_id, "user": user_id},
        )
        .mappings()
        .one_or_none()
    )
    now = _now(connection)
    if (
        row is None
        or row["secret_hash"] is None
        or not hmac.compare_digest(row["secret_hash"], digest)
        or row["consumed_at"] is not None
        or row["expires_at"] <= now
        or row["status"] != "ACTIVE"
        or row["email_verified_at"] is not None
    ):
        return False
    connection.execute(
        text("UPDATE iam.auth_challenges SET consumed_at=:now WHERE id=:id"),
        {"now": now, "id": challenge_id},
    )
    connection.execute(
        text("UPDATE iam.users SET email_verified_at=:now WHERE id=:user"),
        {"now": now, "user": user_id},
    )
    return True


def session_csrf_matches(
    connection: Connection,
    *,
    user_id: UUID,
    session_id: UUID,
    csrf_cookie: SecretStr,
    csrf_header: SecretStr,
) -> bool:
    """Require both presented values and the current persisted session binding."""
    _require_transaction(connection)
    cookie_hash, header_hash = _digest(csrf_cookie), _digest(csrf_header)
    if not cookie_hash or not header_hash or not hmac.compare_digest(cookie_hash, header_hash):
        return False
    if not is_active_browser_session(connection, user_id=user_id, session_id=session_id):
        return False
    stored = connection.execute(
        text("""
        SELECT csrf_token_hash FROM iam.sessions WHERE id=:id AND user_id=:user
          AND revoked_at IS NULL AND rotated_at IS NULL
    """),
        {"id": session_id, "user": user_id},
    ).scalar_one_or_none()
    return isinstance(stored, str) and hmac.compare_digest(stored, cookie_hash)


def is_active_browser_session(connection: Connection, *, user_id: UUID, session_id: UUID) -> bool:
    """MFA sessions must retain a verified factor; ordinary sessions cannot bypass it."""
    _require_transaction(connection)
    if is_active_ordinary_session(connection, user_id=user_id, session_id=session_id):
        return True
    return bool(
        connection.execute(
            text("""
        SELECT EXISTS(SELECT 1 FROM iam.sessions s JOIN iam.users u ON u.id=s.user_id
          WHERE s.id=:id AND s.user_id=:user AND u.status='ACTIVE'
            AND u.email_verified_at IS NOT NULL AND s.mfa_verified_at IS NOT NULL
            AND s.revoked_at IS NULL AND s.rotated_at IS NULL
            AND s.expires_at>clock_timestamp() AND s.family_expires_at>clock_timestamp()
            AND EXISTS(SELECT 1 FROM iam.mfa_factors f WHERE f.user_id=u.id
              AND f.verified_at IS NOT NULL AND f.revoked_at IS NULL))
    """),
            {"user": user_id, "id": session_id},
        ).scalar_one()
    )


def start_proven_mfa_session(connection: Connection, *, user_id: UUID) -> SessionCredentials | None:
    """Trusted caller has verified a fresh unused code under the user lock."""
    if not _lock_user(connection, user_id):
        return None
    eligible = connection.execute(
        text("""
        SELECT EXISTS(SELECT 1 FROM iam.users u WHERE u.id=:id AND u.status='ACTIVE'
          AND u.email_verified_at IS NOT NULL AND EXISTS(SELECT 1 FROM iam.mfa_factors f
            WHERE f.user_id=u.id AND f.verified_at IS NOT NULL AND f.revoked_at IS NULL))
    """),
        {"id": user_id},
    ).scalar_one()
    if not eligible:
        return None
    now = _now(connection)
    return _insert_session(connection, user_id, uuid7(), now + _FAMILY_LIFETIME, now, now)
