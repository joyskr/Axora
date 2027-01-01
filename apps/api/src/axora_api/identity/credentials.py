"""Internal registration and password-login orchestration.

Requires a trusted identity connection, caller-owned transaction, and external
rate limits. No public route, email delivery or MFA fallback is wired yet.
"""

from dataclasses import dataclass
from typing import cast
from uuid import UUID, uuid7

from email_validator import EmailNotValidError, validate_email
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Connection

from .access_tokens import AccessClaims, AccessTokens
from .passwords import Passwords
from .provisioning import ProvisionedWorkspace, provision_personal_workspace
from .session_store import (
    EmailChallenge,
    SessionCredentials,
    is_active_browser_session,
    issue_email_verification,
    start_verified_ordinary_session,
)


@dataclass(frozen=True)
class PendingRegistration:
    workspace: ProvisionedWorkspace
    verification: EmailChallenge


def normalize_email(email: str) -> str:
    if len(email) > 254 or email != email.strip():
        raise ValueError("Invalid email")
    try:
        normalized = validate_email(email, check_deliverability=False).normalized.casefold()
    except EmailNotValidError:
        raise ValueError("Invalid email") from None
    if len(normalized) > 254:
        raise ValueError("Invalid email")
    return normalized


def register_pending_verification(
    connection: Connection,
    *,
    passwords: Passwords,
    email: str,
    password: SecretStr,
    display_name: str | None,
    terms_version: str,
    current_terms_version: str,
    region: str,
    currency: str,
) -> PendingRegistration:
    if not connection.in_transaction():
        raise RuntimeError("Registration requires caller-owned transaction")
    if not current_terms_version or terms_version != current_terms_version:
        raise ValueError("Current terms acceptance required")
    normalized = normalize_email(email)
    hashed = passwords.hash_new(password)
    # Workspace and single-use challenge are atomic, including on caught errors.
    with connection.begin_nested():
        workspace = provision_personal_workspace(
            connection,
            email=normalized,
            password_hash=hashed,
            display_name=display_name,
            terms_version=terms_version,
            region=region,
            currency=currency,
            request_id=uuid7(),
        )
        verification = issue_email_verification(connection, user_id=workspace.user_id)
        if verification is None:
            raise RuntimeError("Verification challenge unavailable")
        return PendingRegistration(workspace, verification)


def prove_password(
    connection: Connection, *, passwords: Passwords, email: str, password: SecretStr
) -> UUID | None:
    if not connection.in_transaction():
        raise RuntimeError("Authentication requires caller-owned transaction")
    try:
        normalized = normalize_email(email)
    except ValueError:
        passwords.verify(password, None)
        return None
    row = (
        connection.execute(
            text("SELECT id,password_hash FROM iam.users WHERE email_normalized=:email"),
            {"email": normalized},
        )
        .mappings()
        .one_or_none()
    )
    stored = row["password_hash"] if row is not None else None
    if not passwords.verify(password, stored) or row is None or stored is None:
        return None
    # Verify on the snapshot first, then lock and ensure the password did not
    # change while the KDF ran. Session store rechecks verified active status and MFA.
    current = connection.execute(
        text("SELECT password_hash FROM iam.users WHERE id=:id FOR UPDATE"), {"id": row["id"]}
    ).scalar_one_or_none()
    if current != stored:
        return None
    if len(password.get_secret_value()) >= 12 and passwords.needs_rehash(stored):
        replacement = passwords.hash_new(password)
        connection.execute(
            text("UPDATE iam.users SET password_hash=:hash WHERE id=:id"),
            {"hash": replacement.get_secret_value(), "id": row["id"]},
        )
    return cast(UUID, row["id"])


def authenticate_ordinary_password(
    connection: Connection, *, passwords: Passwords, email: str, password: SecretStr
) -> SessionCredentials | None:
    user_id = prove_password(connection, passwords=passwords, email=email, password=password)
    if user_id is None:
        return None
    return start_verified_ordinary_session(connection, authenticated_user_id=user_id)


def authenticate_access(
    connection: Connection, *, tokens: AccessTokens, access: SecretStr
) -> AccessClaims | None:
    """JWT alone never authorizes a revoked/rotated/deactivated/foreign session."""
    if not connection.in_transaction():
        raise RuntimeError("Authentication requires caller-owned transaction")
    claims = tokens.verify(access)
    if claims is None or not is_active_browser_session(
        connection, user_id=claims.user_id, session_id=claims.session_id
    ):
        return None
    return claims
