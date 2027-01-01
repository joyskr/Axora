"""Contract-bound project metadata operations; media linking is separately gated."""

import hashlib
import json
from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid7

from fastapi import APIRouter, Header, Path, Query, Response
from pydantic import UUID7, BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal, MutationPrincipal
from ..identity.organizations import UUID7_PATTERN, _parse_cursor, get_for_user

router = APIRouter(prefix="/api/v1/organizations/{org_id}/projects", tags=["projects"])
ResourceId = Annotated[str, Path(pattern=UUID7_PATTERN)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)]


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    name: str = Field(max_length=120)
    created_at: datetime


class ProjectWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)


class ProjectPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Project]
    next_cursor: str | None


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", "Project not found.")


# Evaluate active ownership in the same statement as the project access.
_OWNER = """EXISTS (
    SELECT 1 FROM iam.organizations o
    JOIN iam.organization_members m ON m.org_id=o.id
    JOIN iam.users u ON u.id=m.user_id
    WHERE o.id=:org AND o.kind='PERSONAL' AND o.status='ACTIVE'
      AND o.owner_user_id=:actor AND u.id=:actor AND u.status='ACTIVE'
      AND m.active AND m.role='OWNER'
)"""


def _load(session: Session, org: UUID, project: UUID, user: UUID, *, lock: bool = False) -> Project:
    sql = (
        """SELECT id,name,created_at FROM assets.projects
             WHERE org_id=:org AND id=:id AND deleted_at IS NULL AND """
        + _OWNER
    )
    if lock:
        sql += " FOR UPDATE"
    row = (
        session.execute(text(sql), {"org": org, "id": project, "actor": user})
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise _not_found()
    return Project.model_validate(dict(row))


def _audit(session: Session, user: UUID, org: UUID, project: UUID, action: str) -> None:
    session.execute(
        text("""
        INSERT INTO ops.audit_logs(id,actor_user_id,org_id,action,target_type,target_id,request_id)
        VALUES (:id,:actor,:org,:action,'PROJECT',:project,:request)
        """),
        {
            "id": uuid7(),
            "actor": user,
            "org": org,
            "action": action,
            "project": project,
            "request": uuid7(),
        },
    )


def create_project(
    session: Session, user: UUID, org: UUID, body: ProjectWrite, key: str
) -> Project:
    """Caller transaction owns commit/rollback; idempotency and audit commit together."""
    get_for_user(session, user, org)
    scope = f"organization:{org}:actor:{user}"
    # Hash the request; no raw project names in diagnostics or idempotency key.
    digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    params = {"scope": scope, "key": key, "hash": digest}
    claim = session.execute(
        text("""
        INSERT INTO ops.idempotency_records(scope,operation,key,request_hash,expires_at)
        VALUES (:scope,'createProject',:key,:hash,clock_timestamp()+interval '24 hours')
        ON CONFLICT (scope,operation,key) DO NOTHING RETURNING key
        """),
        params,
    ).scalar_one_or_none()
    if claim is None:
        old = (
            session.execute(
                text("""
            SELECT request_hash,resource_id,response_status,response_body,
                   expires_at > clock_timestamp() AS unexpired
            FROM ops.idempotency_records
            WHERE scope=:scope AND operation='createProject' AND key=:key
            """),
                params,
            )
            .mappings()
            .one_or_none()
        )
        if old is None or not old["unexpired"] or old["request_hash"] != digest:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Use a new idempotency key.")
        if old["response_status"] != 201 or old["resource_id"] is None:
            raise ApiError(409, "REQUEST_IN_PROGRESS", "Request in progress.")
        # Re-evaluate access and avoid replaying deleted resources.
        get_for_user(session, user, org)
        _load(session, org, old["resource_id"], user)
        return Project.model_validate(old["response_body"])
    # A conflicting request may have waited for another transaction; recheck access.
    get_for_user(session, user, org)
    row = (
        session.execute(
            text(
                """
        INSERT INTO assets.projects(id,org_id,name,created_by)
        SELECT :id,:org,:name,:actor WHERE """
                + _OWNER
                + " RETURNING id,name,created_at"
            ),
            {"id": uuid7(), "org": org, "name": body.name, "actor": user},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise _not_found()
    project = Project.model_validate(dict(row))
    _audit(session, user, org, project.id, "PROJECT_CREATED")
    session.execute(
        text("""
        UPDATE ops.idempotency_records SET resource_id=:id,response_status=201,
            response_body=CAST(:result AS jsonb)
        WHERE scope=:scope AND operation='createProject' AND key=:key
        """),
        {**params, "id": project.id, "result": json.dumps(project.model_dump(mode="json"))},
    )
    return project


@router.get("", response_model=ProjectPage, operation_id="listProjects")
def list_projects(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ProjectPage:
    try:
        org = UUID(org_id)
        get_for_user(session, principal.user_id, org)
        after = _parse_cursor(cursor)
        rows = (
            session.execute(
                text(
                    """
            SELECT id,name,created_at FROM assets.projects
            WHERE org_id=:org AND deleted_at IS NULL
              AND (CAST(:after AS uuid) IS NULL OR id > CAST(:after AS uuid))
            AND """
                    + _OWNER
                    + " ORDER BY id LIMIT :limit"
                ),
                {"org": org, "actor": principal.user_id, "after": after, "limit": limit + 1},
            )
            .mappings()
            .all()
        )
        items = [Project.model_validate(dict(row)) for row in rows[:limit]]
        return ProjectPage(
            items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None
        )
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.post("", status_code=201, response_model=Project, operation_id="createProject")
def create(
    org_id: ResourceId,
    body: ProjectWrite,
    key: IdempotencyKey,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Project:
    try:
        with session.begin():
            return create_project(session, principal.user_id, UUID(org_id), body, key)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.get("/{project_id}", response_model=Project, operation_id="getProject")
def get(
    org_id: ResourceId,
    project_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
) -> Project:
    try:
        get_for_user(session, principal.user_id, UUID(org_id))
        return _load(session, UUID(org_id), UUID(project_id), principal.user_id)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.patch("/{project_id}", response_model=Project, operation_id="renameProject")
def rename(
    org_id: ResourceId,
    project_id: ResourceId,
    body: ProjectWrite,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Project:
    try:
        org, project = UUID(org_id), UUID(project_id)
        with session.begin():
            get_for_user(session, principal.user_id, org)
            _load(session, org, project, principal.user_id, lock=True)
            get_for_user(session, principal.user_id, org)
            row = (
                session.execute(
                    text(
                        """UPDATE assets.projects SET name=:name
                    WHERE org_id=:org AND id=:id AND deleted_at IS NULL AND """
                        + _OWNER
                        + " RETURNING id,name,created_at"
                    ),
                    {"org": org, "id": project, "name": body.name, "actor": principal.user_id},
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise _not_found()
            _audit(session, principal.user_id, org, project, "PROJECT_RENAMED")
            return Project.model_validate(dict(row))
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.delete("/{project_id}", status_code=204, operation_id="deleteProject")
def delete(
    org_id: ResourceId,
    project_id: ResourceId,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Response:
    try:
        org, project = UUID(org_id), UUID(project_id)
        with session.begin():
            get_for_user(session, principal.user_id, org)
            _load(session, org, project, principal.user_id, lock=True)
            get_for_user(session, principal.user_id, org)
            deleted = session.execute(
                text(
                    """UPDATE assets.projects SET deleted_at=clock_timestamp()
                    WHERE org_id=:org AND id=:id AND deleted_at IS NULL AND """
                    + _OWNER
                    + " RETURNING id"
                ),
                {"org": org, "id": project, "actor": principal.user_id},
            ).scalar_one_or_none()
            if deleted is None:
                raise _not_found()
            session.execute(
                text("""UPDATE ops.idempotency_records SET response_body=NULL
                    WHERE scope=:scope AND operation='createProject' AND resource_id=:id"""),
                {"scope": f"organization:{org}:actor:{principal.user_id}", "id": project},
            )
            session.execute(
                text("DELETE FROM assets.project_assets WHERE org_id=:org AND project_id=:id"),
                {"org": org, "id": project},
            )
            _audit(session, principal.user_id, org, project, "PROJECT_DELETED")
        return Response(status_code=204)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None
