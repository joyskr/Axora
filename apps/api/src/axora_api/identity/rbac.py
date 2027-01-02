"""Granular platform authorization. Future admin domains must use the same gate."""

import hashlib
import json
from datetime import datetime
from uuid import UUID, uuid7

from pydantic import UUID7, BaseModel, ConfigDict, SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from ..errors import ApiError
from .access_tokens import AccessClaims
from .permission_catalog import PERMISSIONS
from .recovery_mfa import revoke_all
from .session_store import is_active_browser_session, session_csrf_matches


def require_permission(conn: Connection, claims: AccessClaims, permission: str) -> None:
    roles = PERMISSIONS.get(permission)
    if not roles or not is_active_browser_session(
        conn, user_id=claims.user_id, session_id=claims.session_id
    ):
        raise ApiError(403, "FORBIDDEN", "Permission denied.")
    mfa = conn.execute(
        text("""
        SELECT mfa_verified_at IS NOT NULL FROM iam.sessions
        WHERE id=:id AND user_id=:user AND revoked_at IS NULL AND rotated_at IS NULL
    """),
        {"id": claims.session_id, "user": claims.user_id},
    ).scalar_one_or_none()
    actual = (
        conn.execute(
            text("""
        SELECT r.role_code FROM iam.user_roles r JOIN iam.role_permissions p
          ON p.role_code=r.role_code
        WHERE r.user_id=:user AND p.permission_code=:permission
    """),
            {"user": claims.user_id, "permission": permission},
        )
        .scalars()
        .all()
    )
    if not mfa or not roles.intersection(actual):
        raise ApiError(403, "FORBIDDEN", "Permission denied.")


class AdminUser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    email_redacted: str
    status: str
    created_at: datetime


class AdminUserPage(BaseModel):
    items: list[AdminUser]
    next_cursor: str | None


class RbacService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def users(self, claims: AccessClaims, cursor: str | None, limit: int) -> AdminUserPage:
        after = None
        if cursor is not None:
            try:
                after = UUID(cursor)
                if after.version != 7 or str(after) != cursor:
                    raise ValueError()
            except ValueError:
                raise ApiError(422, "VALIDATION_FAILED", "Invalid user cursor.") from None
        try:
            with self.engine.begin() as conn:
                require_permission(conn, claims, "support.users.read")
                rows = (
                    conn.execute(
                        text("""
                    SELECT id,left(email_normalized,1)||'***@***' AS email_redacted,
                      status,created_at
                    FROM iam.users WHERE (CAST(:after AS uuid) IS NULL OR id>:after)
                    ORDER BY id LIMIT :limit
                """),
                        {"after": after, "limit": limit + 1},
                    )
                    .mappings()
                    .all()
                )
                items = [AdminUser.model_validate(dict(r)) for r in rows[:limit]]
                return AdminUserPage(
                    items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None
                )
        except SQLAlchemyError:
            raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Authorization unavailable.") from None

    def assign(
        self,
        claims: AccessClaims,
        *,
        target: UUID,
        role: str,
        enabled: bool,
        reason: str,
        key: str,
        csrf_cookie: str,
        csrf_header: str,
    ) -> None:
        if role not in {
            "SUPPORT_AGENT",
            "CONTENT_MODERATOR",
            "FINANCE_ADMIN",
            "TECHNICAL_ADMIN",
            "SUPER_ADMIN",
        }:
            raise ApiError(422, "VALIDATION_FAILED", "Invalid staff role.")
        if not reason.strip():
            raise ApiError(422, "VALIDATION_FAILED", "An audit reason is required.")
        if target == claims.user_id:
            raise ApiError(403, "FORBIDDEN", "Self role assignment is not permitted.")
        fingerprint = hashlib.sha256(
            json.dumps([str(target), role, enabled, reason], separators=(",", ":")).encode()
        ).hexdigest()
        scope = f"role-assignment:{claims.user_id}"
        operation = "adminAssignRole"
        params = {"scope": scope, "op": operation, "key": key, "hash": fingerprint}
        try:
            with self.engine.begin() as conn:
                require_permission(conn, claims, "security.roles.assign")
                if not conn.execute(
                    text("SELECT iam.runtime_lock_role_users(:actor,:target)"),
                    {"actor": claims.user_id, "target": target},
                ).scalar_one():
                    raise ApiError(404, "NOT_FOUND", "User not found.")
                require_permission(conn, claims, "security.roles.assign")
                if not session_csrf_matches(
                    conn,
                    user_id=claims.user_id,
                    session_id=claims.session_id,
                    csrf_cookie=SecretStr(csrf_cookie),
                    csrf_header=SecretStr(csrf_header),
                ):
                    raise ApiError(403, "FORBIDDEN", "CSRF verification failed.")
                previous = (
                    conn.execute(
                        text("""
                    SELECT request_hash,expires_at>clock_timestamp() AS live,response_status
                    FROM ops.idempotency_records WHERE scope=:scope AND operation=:op AND key=:key
                """),
                        params,
                    )
                    .mappings()
                    .one_or_none()
                )
                if previous is not None:
                    if (
                        previous["request_hash"] == fingerprint
                        and previous["live"]
                        and previous["response_status"] == 204
                    ):
                        return
                    raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Idempotency key conflict.")
                if (
                    enabled
                    and not conn.execute(
                        text("""
                    SELECT EXISTS(SELECT 1 FROM iam.users u WHERE u.id=:id
                      AND u.status='ACTIVE' AND u.email_verified_at IS NOT NULL
                      AND EXISTS(SELECT 1 FROM iam.mfa_factors f WHERE f.user_id=u.id
                        AND f.verified_at IS NOT NULL AND f.revoked_at IS NULL))
                """),
                        {"id": target},
                    ).scalar_one()
                ):
                    raise ApiError(
                        409, "STATE_CONFLICT", "Verify account MFA before assigning staff access."
                    )
                if enabled:
                    change = conn.execute(
                        text("""
                        INSERT INTO iam.user_roles(user_id,role_code) VALUES (:id,:role)
                        ON CONFLICT DO NOTHING
                    """),
                        {"id": target, "role": role},
                    )
                else:
                    change = conn.execute(
                        text("""
                        DELETE FROM iam.user_roles WHERE user_id=:id AND role_code=:role
                    """),
                        {"id": target, "role": role},
                    )
                if change.rowcount:
                    revoke_all(conn, target)
                conn.execute(
                    text("""
                    INSERT INTO ops.audit_logs(id,actor_user_id,action,target_type,target_id,
                      reason,request_id,metadata)
                    VALUES (:id,:actor,'ROLE_ASSIGNMENT','USER',:target,:reason,:request,
                      jsonb_build_object('role',CAST(:role AS text),
                                         'enabled',CAST(:enabled AS boolean)))
                """),
                    {
                        "id": uuid7(),
                        "actor": claims.user_id,
                        "target": target,
                        "reason": reason,
                        "request": uuid7(),
                        "role": role,
                        "enabled": enabled,
                    },
                )
                conn.execute(
                    text("""
                    INSERT INTO ops.idempotency_records(scope,operation,key,request_hash,
                      expires_at,response_status)
                    VALUES (:scope,:op,:key,:hash,clock_timestamp()+interval '24 hours',204)
                """),
                    params,
                )
        except SQLAlchemyError:
            raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Authorization unavailable.") from None
