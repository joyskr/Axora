"""Password reset and TOTP challenge operations; caller owns identity transaction."""

import base64
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import quote, urlencode
from uuid import UUID, uuid7

from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Connection

from ..errors import ApiError
from .passwords import Passwords
from .session_store import (
    EmailChallenge,
    SessionCredentials,
    _digest,
    _lock_user,
    _now,
    _secret,
    is_active_browser_session,
    start_proven_mfa_session,
)


class FactorSecrets(Protocol):
    """External secret-store seam. Only an isolated memory implementation is tested."""

    def put(self, secret: SecretStr) -> str: ...
    def get(self, reference: str) -> SecretStr | None: ...


def revoke_all(conn: Connection, user: UUID) -> None:
    conn.execute(
        text("""
        UPDATE iam.sessions SET revoked_at=clock_timestamp()
        WHERE user_id=:id AND revoked_at IS NULL
    """),
        {"id": user},
    )
    conn.execute(
        text("""
        UPDATE iam.auth_challenges SET consumed_at=clock_timestamp()
        WHERE user_id=:id AND consumed_at IS NULL
    """),
        {"id": user},
    )


def audit(conn: Connection, actor: UUID, target: UUID, action: str) -> None:
    conn.execute(
        text("""
        INSERT INTO ops.audit_logs(id,actor_user_id,action,target_type,target_id,request_id)
        VALUES (:id,:actor,:action,'USER',:target,:request)
    """),
        {"id": uuid7(), "actor": actor, "target": target, "action": action, "request": uuid7()},
    )


def issue_reset(conn: Connection, email: str) -> EmailChallenge | None:
    user = conn.execute(
        text("""
        SELECT id FROM iam.users WHERE email_normalized=:email
          AND status IN ('ACTIVE','RESTRICTED') AND email_verified_at IS NOT NULL
          AND password_hash IS NOT NULL FOR UPDATE
    """),
        {"email": email},
    ).scalar_one_or_none()
    if user is None:
        return None
    recent = conn.execute(
        text("""
        SELECT EXISTS(SELECT 1 FROM iam.auth_challenges WHERE user_id=:id
          AND purpose='PASSWORD_RESET' AND created_at>clock_timestamp()-interval '60 seconds')
    """),
        {"id": user},
    ).scalar_one()
    if recent:
        return None
    now = _now(conn)
    raw, challenge = _secret(), uuid7()
    conn.execute(
        text("""
        UPDATE iam.auth_challenges SET consumed_at=:now WHERE user_id=:id
          AND purpose='PASSWORD_RESET' AND consumed_at IS NULL
    """),
        {"id": user, "now": now},
    )
    conn.execute(
        text("""
        INSERT INTO iam.auth_challenges(id,user_id,purpose,secret_hash,expires_at,created_at)
        VALUES (:challenge,:user,'PASSWORD_RESET',:hash,:expires,:now)
    """),
        {
            "challenge": challenge,
            "user": user,
            "hash": _digest(raw),
            "expires": now + timedelta(minutes=15),
            "now": now,
        },
    )
    return EmailChallenge(
        challenge, SecretStr(f"{challenge}.{raw.get_secret_value()}"), now + timedelta(minutes=15)
    )


def consume_reset(
    conn: Connection, token: SecretStr, password: SecretStr, passwords: Passwords
) -> bool:
    raw = token.get_secret_value()
    if len(raw) != 80 or raw[36] != ".":
        return False
    try:
        challenge = UUID(raw[:36])
    except ValueError:
        return False
    digest = _digest(SecretStr(raw[37:]))
    if not digest or challenge.version != 7:
        return False
    user = conn.execute(
        text("""
        SELECT user_id FROM iam.auth_challenges WHERE id=:id AND purpose='PASSWORD_RESET'
    """),
        {"id": challenge},
    ).scalar_one_or_none()
    if user is None or not _lock_user(conn, user):
        return False
    row = (
        conn.execute(
            text("""
        SELECT c.secret_hash,c.expires_at,c.consumed_at,u.status,u.email_verified_at
        FROM iam.auth_challenges c JOIN iam.users u ON u.id=c.user_id
        WHERE c.id=:id AND c.user_id=:user AND c.purpose='PASSWORD_RESET' FOR UPDATE OF c
    """),
            {"id": challenge, "user": user},
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or row["consumed_at"] is not None
        or row["expires_at"] <= _now(conn)
        or row["status"] not in ("ACTIVE", "RESTRICTED")
        or row["email_verified_at"] is None
        or not row["secret_hash"]
        or not hmac.compare_digest(row["secret_hash"], digest)
    ):
        return False
    replacement = passwords.hash_new(password)
    conn.execute(
        text("UPDATE iam.users SET password_hash=:hash WHERE id=:id"),
        {"hash": replacement.get_secret_value(), "id": user},
    )
    revoke_all(conn, user)
    audit(conn, user, user, "PASSWORD_RESET")
    return True


def totp(secret: SecretStr, counter: int) -> str:
    key = base64.b32decode(secret.get_secret_value(), casefold=False)
    digest = hmac.digest(key, counter.to_bytes(8, "big"), hashlib.sha1)
    offset = digest[-1] & 15
    return f"{(int.from_bytes(digest[offset : offset + 4], 'big') & 0x7FFFFFFF) % 1000000:06d}"


def _proof(
    conn: Connection,
    user: UUID,
    factor: UUID,
    secret: SecretStr,
    code: str,
    now: datetime,
) -> bool:
    if not re.fullmatch(r"[0-9]{6}", code):
        return False
    current = int(now.timestamp()) // 30
    match = next(
        (
            step
            for step in (current, current - 1, current + 1)
            if hmac.compare_digest(totp(secret, step), code)
        ),
        None,
    )
    if match is None:
        return False
    marker = hashlib.sha256(f"{factor}:{match}".encode()).hexdigest()
    used = conn.execute(
        text("""
        SELECT EXISTS(SELECT 1 FROM iam.auth_challenges WHERE user_id=:user
          AND purpose='MFA_TOTP_USED' AND secret_hash=:hash)
    """),
        {"user": user, "hash": marker},
    ).scalar_one()
    if used:
        return False
    conn.execute(
        text("""
        INSERT INTO iam.auth_challenges(id,user_id,purpose,secret_hash,expires_at,consumed_at)
        VALUES (:id,:user,'MFA_TOTP_USED',:hash,:expires,:now)
    """),
        {
            "id": uuid7(),
            "user": user,
            "hash": marker,
            "expires": now + timedelta(minutes=5),
            "now": now,
        },
    )
    return True


def _challenge(conn: Connection, user: UUID, purpose: str) -> UUID:
    now, challenge = _now(conn), uuid7()
    conn.execute(
        text("""
        INSERT INTO iam.auth_challenges(id,user_id,purpose,expires_at,created_at)
        VALUES (:id,:user,:purpose,:expires,:now)
    """),
        {
            "id": challenge,
            "user": user,
            "purpose": purpose,
            "expires": now + timedelta(minutes=5),
            "now": now,
        },
    )
    return challenge


def setup(conn: Connection, user: UUID, session: UUID, store: FactorSecrets) -> tuple[UUID, str]:
    if not _lock_user(conn, user) or not is_active_browser_session(
        conn, user_id=user, session_id=session
    ):
        raise ApiError(401, "AUTH_REQUIRED", "Authentication required.")
    if verified_factor(conn, user) is not None:
        raise ApiError(409, "STATE_CONFLICT", "MFA is already configured.")
    # Pending enrollment must not prevent normal access; restart revokes only pending factors.
    conn.execute(
        text("""
        UPDATE iam.mfa_factors SET revoked_at=clock_timestamp() WHERE user_id=:user
          AND verified_at IS NULL AND revoked_at IS NULL
    """),
        {"user": user},
    )
    secret = SecretStr(base64.b32encode(secrets.token_bytes(20)).decode())
    ref = store.put(secret)
    factor = uuid7()
    conn.execute(
        text("""
        INSERT INTO iam.mfa_factors(id,user_id,kind,secret_ref)
        VALUES (:id,:user,'TOTP',:ref)
    """),
        {"id": factor, "user": user, "ref": ref},
    )
    challenge = _challenge(conn, user, f"MFA_SETUP:{factor}:{session}")
    uri = (
        "otpauth://totp/"
        + quote(f"Axora:{user}")
        + "?"
        + urlencode(
            {
                "secret": secret.get_secret_value(),
                "issuer": "Axora",
                "algorithm": "SHA1",
                "digits": 6,
                "period": 30,
            }
        )
    )
    return challenge, uri


def verified_factor(conn: Connection, user: UUID) -> tuple[UUID, str] | None:
    row = conn.execute(
        text("""
        SELECT id,secret_ref FROM iam.mfa_factors WHERE user_id=:user AND kind='TOTP'
          AND verified_at IS NOT NULL AND revoked_at IS NULL ORDER BY id LIMIT 1
    """),
        {"user": user},
    ).one_or_none()
    return (row[0], row[1]) if row else None


def login_challenge(conn: Connection, user: UUID) -> UUID:
    conn.execute(
        text("""
        UPDATE iam.auth_challenges SET consumed_at=clock_timestamp() WHERE user_id=:user
          AND purpose='MFA_LOGIN' AND consumed_at IS NULL
    """),
        {"user": user},
    )
    return _challenge(conn, user, "MFA_LOGIN")


def complete_inline(
    conn: Connection, user: UUID, code: str, store: FactorSecrets
) -> SessionCredentials | None:
    factor = verified_factor(conn, user)
    secret = store.get(factor[1]) if factor else None
    if (
        factor is None
        or secret is None
        or not _proof(conn, user, factor[0], secret, code, _now(conn))
    ):
        return None
    return start_proven_mfa_session(conn, user_id=user)


def verify(
    conn: Connection, challenge: UUID, code: str, store: FactorSecrets
) -> SessionCredentials | None:
    user = conn.execute(
        text("""
        SELECT user_id FROM iam.auth_challenges WHERE id=:id
          AND (purpose='MFA_LOGIN' OR purpose LIKE 'MFA_SETUP:%')
    """),
        {"id": challenge},
    ).scalar_one_or_none()
    if user is None or not _lock_user(conn, user):
        return None
    row = (
        conn.execute(
            text("""
        SELECT c.purpose,c.expires_at,c.consumed_at,u.status,u.email_verified_at
        FROM iam.auth_challenges c JOIN iam.users u ON u.id=c.user_id
        WHERE c.id=:id AND c.user_id=:user FOR UPDATE OF c
    """),
            {"id": challenge, "user": user},
        )
        .mappings()
        .one_or_none()
    )
    now = _now(conn)
    if (
        row is None
        or row["expires_at"] <= now
        or row["consumed_at"] is not None
        or row["status"] != "ACTIVE"
        or row["email_verified_at"] is None
    ):
        return None
    # One attempt per challenge; caller must commit invalid-code consumption too.
    conn.execute(
        text("UPDATE iam.auth_challenges SET consumed_at=:now WHERE id=:id"),
        {"id": challenge, "now": now},
    )
    purpose = row["purpose"]
    if purpose == "MFA_LOGIN":
        return complete_inline(conn, user, code, store)
    _, factor_text, session_text = purpose.split(":")
    factor, session = UUID(factor_text), UUID(session_text)
    if not is_active_browser_session(conn, user_id=user, session_id=session):
        return None
    ref = conn.execute(
        text("""
        SELECT secret_ref FROM iam.mfa_factors WHERE id=:id AND user_id=:user
          AND verified_at IS NULL AND revoked_at IS NULL AND kind='TOTP'
    """),
        {"id": factor, "user": user},
    ).scalar_one_or_none()
    secret = store.get(ref) if ref else None
    if secret is None or not _proof(conn, user, factor, secret, code, now):
        return None
    conn.execute(
        text("UPDATE iam.mfa_factors SET verified_at=:now WHERE id=:id"), {"now": now, "id": factor}
    )
    revoke_all(conn, user)
    audit(conn, user, user, "MFA_ENROLLED")
    return start_proven_mfa_session(conn, user_id=user)
