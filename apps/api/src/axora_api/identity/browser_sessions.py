"""Approved ordinary browser session flow. Explicit identity-engine injection only."""

import hmac
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid7

from pydantic import UUID7, BaseModel, ConfigDict, SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from ..errors import ApiError
from . import recovery_mfa
from .access_tokens import AccessClaims, AccessTokens, IssuedAccess
from .credentials import authenticate_access, normalize_email, prove_password
from .passwords import Passwords
from .registration import RegistrationLimits, RetryableDelivery, VerificationDelivery
from .session_store import (
    SessionCredentials,
    is_active_browser_session,
    revoke_own_family,
    rotate_ordinary_session,
    session_csrf_matches,
    start_verified_ordinary_session,
)


class User(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    email: str
    display_name: str | None
    email_verified: Literal[True]
    status: Literal["ACTIVE"]


class PersonalOrganization(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    name: str
    kind: Literal["PERSONAL"]
    role: Literal["OWNER"]


class AuthenticatedSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mfa_required: Literal[False] = False
    user: User
    organization: PersonalOrganization
    expires_at: datetime
    refresh_expires_at: datetime
    csrf_token: str


class SessionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    created_at: datetime
    expires_at: datetime
    current: bool
    revoked_at: datetime | None


class SessionPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[SessionItem]
    next_cursor: str | None


def denied() -> ApiError:
    return ApiError(401, "AUTH_REQUIRED", "Authentication required.")


def unavailable() -> ApiError:
    return ApiError(503, "TEMPORARILY_UNAVAILABLE", "Authentication unavailable.")


def csrf_pair(cookie: str | None, header: str | None) -> tuple[SecretStr, SecretStr]:
    if (
        not cookie
        or not header
        or len(cookie) != 43
        or len(header) != 43
        or not cookie.isascii()
        or not header.isascii()
        or not hmac.compare_digest(cookie, header)
    ):
        raise ApiError(403, "FORBIDDEN", "CSRF verification failed.")
    return SecretStr(cookie), SecretStr(header)


class BrowserSessions:
    """Test-gated service; separate role from normal business and registration engines."""

    def __init__(
        self,
        *,
        engine: Engine,
        signing_key: SecretStr,
        origin: str,
        factor_secrets: recovery_mfa.FactorSecrets | None = None,
        recovery_delivery: VerificationDelivery | None = None,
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
        self.engine = engine
        self.origin = origin
        self.passwords = Passwords()
        self.tokens = AccessTokens(signing_key)
        self.limits = RegistrationLimits()
        self.factor_secrets = factor_secrets
        self.recovery_delivery = recovery_delivery

    def _result(
        self,
        conn: Connection,
        credentials: SessionCredentials,
    ) -> tuple[AuthenticatedSession, SessionCredentials, IssuedAccess]:
        row = (
            conn.execute(
                text("""
            SELECT u.id,u.email_normalized AS email,u.display_name,
              u.email_verified_at IS NOT NULL AS email_verified,u.status,
              o.id AS org_id,o.name,o.kind,m.role
            FROM iam.users u JOIN iam.organizations o ON o.owner_user_id=u.id
            JOIN iam.organization_members m ON m.org_id=o.id AND m.user_id=u.id
            WHERE u.id=:user AND u.status='ACTIVE' AND u.email_verified_at IS NOT NULL
              AND o.status='ACTIVE' AND o.kind='PERSONAL' AND m.active AND m.role='OWNER'
        """),
                {"user": credentials.user_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise denied()
        access = self.tokens.issue(credentials)
        result = AuthenticatedSession(
            user=User.model_validate(
                {k: row[k] for k in ("id", "email", "display_name", "email_verified", "status")}
            ),
            organization=PersonalOrganization.model_validate(
                {"id": row["org_id"], "name": row["name"], "kind": row["kind"], "role": row["role"]}
            ),
            expires_at=access.expires_at,
            refresh_expires_at=credentials.family_expires_at,
            csrf_token=credentials.csrf.get_secret_value(),
        )
        return result, credentials, access

    def login(
        self,
        *,
        peer: str,
        email: str,
        password: SecretStr,
        mfa_code: str,
    ) -> tuple[AuthenticatedSession, SessionCredentials, IssuedAccess] | UUID:
        try:
            normalized = normalize_email(email)
        except ValueError:
            raise ApiError(422, "VALIDATION_FAILED", "Request validation failed.") from None
        with self.limits.admit(peer, normalized):
            try:
                with self.engine.begin() as conn:
                    user = prove_password(
                        conn, passwords=self.passwords, email=normalized, password=password
                    )
                    if user is None:
                        raise denied()
                    active = conn.execute(
                        text("""
                        SELECT status='ACTIVE' AND email_verified_at IS NOT NULL
                        FROM iam.users WHERE id=:id
                    """),
                        {"id": user},
                    ).scalar_one()
                    if not active:
                        raise denied()
                    if recovery_mfa.verified_factor(conn, user) is not None:
                        if self.factor_secrets is None:
                            raise denied()
                        if not mfa_code:
                            return recovery_mfa.login_challenge(conn, user)
                        credentials = recovery_mfa.complete_inline(
                            conn, user, mfa_code, self.factor_secrets
                        )
                    else:
                        credentials = (
                            None
                            if mfa_code
                            else start_verified_ordinary_session(conn, authenticated_user_id=user)
                        )
                    if credentials is None:
                        raise denied()
                    self._audit(
                        conn, credentials.user_id, credentials.session_id, "SESSION_CREATED"
                    )
                    return self._result(conn, credentials)
            except SQLAlchemyError:
                raise unavailable() from None

    def forgot(self, *, peer: str, email: str) -> None:
        if self.recovery_delivery is None:
            raise unavailable()
        try:
            normalized = normalize_email(email)
        except ValueError:
            raise ApiError(422, "VALIDATION_FAILED", "Request validation failed.") from None
        with self.limits.admit(peer, normalized):
            try:
                with self.engine.begin() as conn:
                    challenge = recovery_mfa.issue_reset(conn, normalized)
            except SQLAlchemyError:
                raise unavailable() from None
            if challenge is not None:
                for _ in range(2):
                    try:
                        self.recovery_delivery.send(normalized, challenge)
                        break
                    except RetryableDelivery:
                        continue
                    except Exception:
                        break

    def reset(self, *, peer: str, token: SecretStr, password: SecretStr) -> None:
        if self.recovery_delivery is None:
            raise unavailable()
        with self.limits.admit(peer):
            try:
                with self.engine.begin() as conn:
                    valid = recovery_mfa.consume_reset(conn, token, password, self.passwords)
                if not valid:
                    raise ApiError(400, "INVALID_REQUEST", "Invalid or expired recovery challenge.")
            except SQLAlchemyError:
                raise unavailable() from None

    def setup_mfa(self, claims: AccessClaims) -> tuple[UUID, str]:
        if self.factor_secrets is None:
            raise unavailable()
        try:
            with self.engine.begin() as conn:
                return recovery_mfa.setup(
                    conn, claims.user_id, claims.session_id, self.factor_secrets
                )
        except SQLAlchemyError:
            raise unavailable() from None

    def verify_mfa(
        self, *, peer: str, challenge: UUID, code: str
    ) -> tuple[AuthenticatedSession, SessionCredentials, IssuedAccess]:
        if self.factor_secrets is None:
            raise unavailable()
        with self.limits.admit(peer):
            try:
                with self.engine.begin() as conn:
                    credentials = recovery_mfa.verify(conn, challenge, code, self.factor_secrets)
                    if credentials is not None:
                        self._audit(
                            conn, credentials.user_id, credentials.session_id, "SESSION_CREATED"
                        )
                        return self._result(conn, credentials)
                raise denied()
            except SQLAlchemyError:
                raise unavailable() from None

    def refresh(
        self,
        *,
        peer: str,
        refresh: str | None,
        csrf_cookie: str | None,
        csrf_header: str | None,
    ) -> tuple[AuthenticatedSession, SessionCredentials, IssuedAccess]:
        cookie, header = csrf_pair(csrf_cookie, csrf_header)
        if not refresh:
            raise denied()
        with self.limits.admit(peer):
            try:
                with self.engine.begin() as conn:
                    rotation = rotate_ordinary_session(
                        conn,
                        refresh=SecretStr(refresh),
                        csrf_cookie=cookie,
                        csrf_header=header,
                    )
                    if rotation.credentials is not None:
                        return self._result(conn, rotation.credentials)
                # Replay revocation has committed; never throw inside its transaction.
                raise ApiError(401, "SESSION_REVOKED", "Session expired or revoked.")
            except SQLAlchemyError:
                raise unavailable() from None

    def authenticate(self, token: str | None) -> AccessClaims:
        if not token:
            raise denied()
        try:
            with self.engine.begin() as conn:
                claims = authenticate_access(conn, tokens=self.tokens, access=SecretStr(token))
                if claims is None:
                    raise denied()
                return claims
        except SQLAlchemyError:
            raise unavailable() from None

    def csrf(self, claims: AccessClaims, cookie: str | None, header: str | None) -> None:
        c, h = csrf_pair(cookie, header)
        try:
            with self.engine.begin() as conn:
                if not session_csrf_matches(
                    conn,
                    user_id=claims.user_id,
                    session_id=claims.session_id,
                    csrf_cookie=c,
                    csrf_header=h,
                ):
                    raise ApiError(403, "FORBIDDEN", "CSRF verification failed.")
        except SQLAlchemyError:
            raise unavailable() from None

    def list(self, claims: AccessClaims, *, cursor: str | None, limit: int) -> SessionPage:
        after = None
        if cursor is not None:
            try:
                after = UUID(cursor)
                if after.version != 7 or str(after) != cursor:
                    raise ValueError()
            except ValueError:
                raise ApiError(422, "VALIDATION_FAILED", "Invalid session cursor.") from None
        try:
            with self.engine.begin() as conn:
                if not is_active_browser_session(
                    conn,
                    user_id=claims.user_id,
                    session_id=claims.session_id,
                ):
                    raise denied()
                rows = (
                    conn.execute(
                        text("""
                    SELECT id,created_at,expires_at,revoked_at,id=:current AS current
                    FROM iam.sessions WHERE user_id=:user AND rotated_at IS NULL
                    AND (CAST(:after AS uuid) IS NULL OR id>:after)
                    ORDER BY id LIMIT :limit
                """),
                        {
                            "user": claims.user_id,
                            "current": claims.session_id,
                            "after": after,
                            "limit": limit + 1,
                        },
                    )
                    .mappings()
                    .all()
                )
                items = [SessionItem.model_validate(dict(row)) for row in rows[:limit]]
                return SessionPage(
                    items=items,
                    next_cursor=str(items[-1].id) if len(rows) > limit else None,
                )
        except SQLAlchemyError:
            raise unavailable() from None

    def revoke(
        self,
        claims: AccessClaims,
        *,
        target: UUID,
        cookie: str | None,
        header: str | None,
    ) -> bool:
        c, h = csrf_pair(cookie, header)
        try:
            with self.engine.begin() as conn:
                # Serialize with rotation, role changes and password updates; re-check
                # current session and CSRF inside the same revocation transaction.
                conn.execute(
                    text("SELECT id FROM iam.users WHERE id=:user FOR UPDATE"),
                    {"user": claims.user_id},
                )
                if not session_csrf_matches(
                    conn,
                    user_id=claims.user_id,
                    session_id=claims.session_id,
                    csrf_cookie=c,
                    csrf_header=h,
                ):
                    raise ApiError(403, "FORBIDDEN", "CSRF verification failed.")
                found = conn.execute(
                    text("""
                    SELECT id FROM iam.sessions WHERE user_id=:user AND id=:target
                      AND rotated_at IS NULL
                """),
                    {"user": claims.user_id, "target": target},
                ).scalar_one_or_none()
                if found is None or not revoke_own_family(
                    conn,
                    user_id=claims.user_id,
                    session_id=target,
                ):
                    raise ApiError(404, "NOT_FOUND", "Session not found.")
                self._audit(conn, claims.user_id, target, "SESSION_REVOKED")
                return target == claims.session_id
        except SQLAlchemyError:
            raise unavailable() from None

    @staticmethod
    def _audit(conn: Connection, user_id: UUID, session_id: UUID, action: str) -> None:
        conn.execute(
            text("""
            INSERT INTO ops.audit_logs(id,actor_user_id,action,target_type,target_id,request_id)
            VALUES (:id,:actor,:action,'SESSION',:target,:request)
        """),
            {
                "id": uuid7(),
                "actor": user_id,
                "action": action,
                "target": session_id,
                "request": uuid7(),
            },
        )
