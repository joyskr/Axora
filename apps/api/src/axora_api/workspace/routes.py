"""Persistent metadata associations and presets; never changes bytes or expiry."""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Literal
from uuid import UUID, uuid7

from fastapi import APIRouter, Query, Response
from pydantic import UUID7, BaseModel, ConfigDict, Field, JsonValue
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal, MutationPrincipal
from ..identity.organizations import _parse_cursor, get_for_user
from ..media.routes import _MEDIA, Media, MediaPage
from ..projects.routes import _OWNER, IdempotencyKey, ResourceId, _load

router = APIRouter(prefix="/api/v1/organizations/{org_id}")
Cursor = Annotated[str | None, Query(max_length=4096)]
Limit = Annotated[int, Query(ge=1, le=100)]
Association = Literal["favorite", "library", "project"]


class AssetLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: UUID7


class PresetWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=120)
    settings: dict[str, JsonValue]


class Preset(PresetWrite):
    id: UUID7


class PresetPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Preset]
    next_cursor: str | None


@contextmanager
def mutation(session: Session) -> Iterator[None]:
    try:
        with session.begin():
            yield
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


def associated(
    session: Session,
    org: UUID,
    actor: UUID,
    kind: Association,
    cursor: str | None,
    limit: int,
    project: UUID | None = None,
) -> MediaPage:
    filters = {
        "favorite": """EXISTS (SELECT 1 FROM assets.media_favorites f
            WHERE f.org_id=a.org_id AND f.asset_id=a.id AND f.user_id=:actor)""",
        "library": """EXISTS (SELECT 1 FROM assets.library_assets l
            WHERE l.org_id=a.org_id AND l.asset_id=a.id)""",
        "project": """EXISTS (SELECT 1 FROM assets.project_assets p
            JOIN assets.projects pr ON pr.org_id=p.org_id AND pr.id=p.project_id
            WHERE p.org_id=a.org_id AND p.asset_id=a.id AND p.project_id=:project
            AND pr.deleted_at IS NULL)""",
    }
    try:
        get_for_user(session, actor, org)
        if project is not None:
            _load(session, org, project, actor)
        after = _parse_cursor(cursor)
        rows = (
            session.execute(
                text(
                    _MEDIA
                    + " AND a.status='ACTIVE' AND "
                    + filters[kind]
                    + " AND (CAST(:after AS uuid) IS NULL OR a.id>CAST(:after AS uuid))"
                    + " ORDER BY a.id LIMIT :limit"
                ),
                {
                    "org": org,
                    "actor": actor,
                    "project": project,
                    "after": after,
                    "limit": limit + 1,
                },
            )
            .mappings()
            .all()
        )
        items = [Media.model_validate(dict(row)) for row in rows[:limit]]
        return MediaPage(items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


def change_association(
    session: Session,
    org: UUID,
    actor: UUID,
    asset: UUID,
    kind: Association,
    add: bool,
    project: UUID | None = None,
    key: str | None = None,
) -> None:
    get_for_user(session, actor, org)
    if project is not None:
        _load(session, org, project, actor, lock=True)
    params = {"org": org, "actor": actor, "asset": asset, "project": project}
    # Serialize with media lifecycle; newer operations must use the same lock.
    # Removal can unlink expired assets but can never touch another tenant.
    locked = session.execute(
        text("SELECT assets.runtime_lock_media(:org,:actor,:asset)"), params
    ).scalar_one()
    if not locked:
        raise ApiError(404, "NOT_FOUND", "Media not found.")
    row = (
        session.execute(
            text(
                """SELECT origin,status,expires_at,deleted_at,
           expires_at>clock_timestamp() AS unexpired
           FROM assets.media_assets WHERE org_id=:org AND id=:asset AND """
                + _OWNER
            ),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Media not found.")
    if add and (
        row["status"] != "ACTIVE"
        or row["deleted_at"] is not None
        or (row["expires_at"] is not None and not row["unexpired"])
    ):
        raise ApiError(404, "NOT_FOUND", "Active media not found.")
    get_for_user(session, actor, org)
    # Project linking requires replay semantics, including conflict on different payload.
    if key is not None:
        digest = hashlib.sha256(f"{project}:{asset}".encode()).hexdigest()
        claim = {
            "scope": f"organization:{org}:actor:{actor}",
            "key": key,
            "hash": digest,
            "asset": asset,
        }
        inserted = session.execute(
            text("""
          INSERT INTO ops.idempotency_records(scope,operation,key,request_hash,expires_at)
          VALUES (:scope,'linkProjectAsset',:key,:hash,clock_timestamp()+interval '24 hours')
          ON CONFLICT (scope,operation,key) DO NOTHING RETURNING key
        """),
            claim,
        ).scalar_one_or_none()
        if inserted is None:
            old = (
                session.execute(
                    text("""
              SELECT request_hash,response_status,expires_at>clock_timestamp() AS valid
              FROM ops.idempotency_records
              WHERE scope=:scope AND operation='linkProjectAsset' AND key=:key
            """),
                    claim,
                )
                .mappings()
                .one()
            )
            if not old["valid"] or old["request_hash"] != digest:
                raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Use a new idempotency key.")
            if old["response_status"] != 204:
                raise ApiError(409, "REQUEST_IN_PROGRESS", "Request in progress.")
            get_for_user(session, actor, org)
            return
    # Never invent the as-yet unconfigured saved-reference policy.
    # Generated assets already have their bytes charged and original retention fixed.
    already_saved = False
    if add and kind != "favorite":
        membership = {
            "library": """SELECT EXISTS(SELECT 1 FROM assets.library_assets
                WHERE org_id=:org AND asset_id=:asset)""",
            "project": """SELECT EXISTS(SELECT 1 FROM assets.project_assets
                WHERE org_id=:org AND project_id=:project AND asset_id=:asset)""",
        }
        already_saved = bool(session.execute(text(membership[kind]), params).scalar_one())
    if add and kind != "favorite" and not already_saved:
        if row["origin"] == "UPLOAD":
            raise ApiError(409, "STATE_CONFLICT", "Saved reference policy unavailable.")
        if row["expires_at"] is None:
            raise ApiError(409, "STATE_CONFLICT", "Generated retention unavailable.")
        locked_quota = session.execute(
            text("SELECT assets.runtime_lock_storage(:org,:actor)"), params
        ).scalar_one()
        if not locked_quota:
            raise ApiError(409, "STORAGE_QUOTA_EXCEEDED", "Storage quota unavailable.")
        quota = session.execute(
            text("""
            SELECT used_bytes::numeric+reserved_bytes::numeric<=quota_bytes
            FROM assets.storage_usage WHERE org_id=:org
        """),
            params,
        ).scalar_one_or_none()
        if quota is not True:
            raise ApiError(409, "STORAGE_QUOTA_EXCEEDED", "Storage quota unavailable.")
    statements = {
        ("favorite", True): """INSERT INTO assets.media_favorites(org_id,user_id,asset_id)
             VALUES (:org,:actor,:asset) ON CONFLICT DO NOTHING""",
        ("favorite", False): """DELETE FROM assets.media_favorites
             WHERE org_id=:org AND user_id=:actor AND asset_id=:asset""",
        ("library", True): """INSERT INTO assets.library_assets(org_id,asset_id,saved_at)
             VALUES (:org,:asset,clock_timestamp()) ON CONFLICT DO NOTHING""",
        ("library", False): """DELETE FROM assets.library_assets
             WHERE org_id=:org AND asset_id=:asset""",
        ("project", True): """INSERT INTO assets.project_assets(org_id,project_id,asset_id)
             VALUES (:org,:project,:asset) ON CONFLICT DO NOTHING""",
        ("project", False): """DELETE FROM assets.project_assets
             WHERE org_id=:org AND project_id=:project AND asset_id=:asset""",
    }
    get_for_user(session, actor, org)
    if (
        add
        and not session.execute(
            text("""
        SELECT status='ACTIVE' AND deleted_at IS NULL
        AND (expires_at IS NULL OR expires_at>clock_timestamp())
        FROM assets.media_assets WHERE org_id=:org AND id=:asset
    """),
            params,
        ).scalar_one()
    ):
        raise ApiError(404, "NOT_FOUND", "Active media not found.")
    changed = session.execute(
        text(statements[kind, add] + " RETURNING asset_id"), params
    ).scalar_one_or_none()
    if changed is not None:
        audit(
            session, org, actor, asset, "MEDIA", f"{kind.upper()}_{'ADDED' if add else 'REMOVED'}"
        )

    if key is not None:
        session.execute(
            text("""
            UPDATE ops.idempotency_records SET response_status=204,resource_id=:asset
            WHERE scope=:scope AND operation='linkProjectAsset' AND key=:key
        """),
            claim,
        )


def audit(
    session: Session, org: UUID, actor: UUID, target: UUID, target_type: str, action: str
) -> None:
    session.execute(
        text("""
        INSERT INTO ops.audit_logs(id,actor_user_id,org_id,action,target_type,target_id,request_id)
        VALUES (:id,:actor,:org,:action,:type,:target,:request)
    """),
        {
            "id": uuid7(),
            "actor": actor,
            "org": org,
            "action": action,
            "type": target_type,
            "target": target,
            "request": uuid7(),
        },
    )


@router.get("/favorites", response_model=MediaPage, operation_id="listFavorites")
def favorites(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Cursor = None,
    limit: Limit = 25,
) -> MediaPage:
    return associated(session, UUID(org_id), principal.user_id, "favorite", cursor, limit)


@router.get("/library", response_model=MediaPage, operation_id="listLibrary")
def library(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Cursor = None,
    limit: Limit = 25,
) -> MediaPage:
    return associated(session, UUID(org_id), principal.user_id, "library", cursor, limit)


@router.get(
    "/projects/{project_id}/assets", response_model=MediaPage, operation_id="listProjectAssets"
)
def project_assets(
    org_id: ResourceId,
    project_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Cursor = None,
    limit: Limit = 25,
) -> MediaPage:
    return associated(
        session, UUID(org_id), principal.user_id, "project", cursor, limit, UUID(project_id)
    )


@router.put("/favorites/{asset_id}", status_code=204, operation_id="favoriteMedia")
def favorite(
    org_id: ResourceId, asset_id: ResourceId, principal: MutationPrincipal, session: DatabaseSession
) -> Response:
    with mutation(session):
        change_association(
            session, UUID(org_id), principal.user_id, UUID(asset_id), "favorite", True
        )
    return Response(status_code=204)


@router.delete("/favorites/{asset_id}", status_code=204, operation_id="unfavoriteMedia")
def unfavorite(
    org_id: ResourceId, asset_id: ResourceId, principal: MutationPrincipal, session: DatabaseSession
) -> Response:
    with mutation(session):
        change_association(
            session, UUID(org_id), principal.user_id, UUID(asset_id), "favorite", False
        )
    return Response(status_code=204)


@router.put("/library/{asset_id}", status_code=204, operation_id="saveLibrary")
def save(
    org_id: ResourceId, asset_id: ResourceId, principal: MutationPrincipal, session: DatabaseSession
) -> Response:
    with mutation(session):
        change_association(
            session, UUID(org_id), principal.user_id, UUID(asset_id), "library", True
        )
    return Response(status_code=204)


@router.delete("/library/{asset_id}", status_code=204, operation_id="unsaveLibrary")
def unsave(
    org_id: ResourceId, asset_id: ResourceId, principal: MutationPrincipal, session: DatabaseSession
) -> Response:
    with mutation(session):
        change_association(
            session, UUID(org_id), principal.user_id, UUID(asset_id), "library", False
        )
    return Response(status_code=204)


@router.post("/projects/{project_id}/assets", status_code=204, operation_id="linkProjectAsset")
def link(
    org_id: ResourceId,
    project_id: ResourceId,
    body: AssetLink,
    key: IdempotencyKey,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Response:
    with mutation(session):
        change_association(
            session,
            UUID(org_id),
            principal.user_id,
            body.asset_id,
            "project",
            True,
            UUID(project_id),
            key,
        )
    return Response(status_code=204)


@router.delete(
    "/projects/{project_id}/assets/{asset_id}", status_code=204, operation_id="unlinkProjectAsset"
)
def unlink(
    org_id: ResourceId,
    project_id: ResourceId,
    asset_id: ResourceId,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Response:
    with mutation(session):
        change_association(
            session,
            UUID(org_id),
            principal.user_id,
            UUID(asset_id),
            "project",
            False,
            UUID(project_id),
        )
    return Response(status_code=204)


@router.get("/presets", response_model=PresetPage, operation_id="listPresets")
def presets(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Cursor = None,
    limit: Limit = 25,
) -> PresetPage:
    try:
        org, actor = UUID(org_id), principal.user_id
        get_for_user(session, actor, org)
        rows = (
            session.execute(
                text(
                    """SELECT id,name,settings FROM assets.prompt_presets
               WHERE org_id=:org AND created_by=:actor AND """
                    + _OWNER
                    + " AND (CAST(:after AS uuid) IS NULL OR id>CAST(:after AS uuid))"
                    + " ORDER BY id LIMIT :limit"
                ),
                {"org": org, "actor": actor, "after": _parse_cursor(cursor), "limit": limit + 1},
            )
            .mappings()
            .all()
        )
        items = [Preset.model_validate(dict(row)) for row in rows[:limit]]
        return PresetPage(items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


def serialize_settings(body: PresetWrite) -> str:
    try:
        return json.dumps(body.settings, allow_nan=False)
    except ValueError, TypeError, RecursionError:
        raise ApiError(422, "VALIDATION_FAILED", "Invalid preset settings.") from None


@router.post("/presets", status_code=201, response_model=Preset, operation_id="createPreset")
def create_preset(
    org_id: ResourceId, body: PresetWrite, principal: MutationPrincipal, session: DatabaseSession
) -> Preset:
    org, actor = UUID(org_id), principal.user_id
    with mutation(session):
        get_for_user(session, actor, org)
        row = (
            session.execute(
                text(
                    """INSERT INTO assets.prompt_presets(id,org_id,created_by,name,settings)
            SELECT :id,:org,:actor,:name,CAST(:settings AS jsonb) WHERE """
                    + _OWNER
                    + " RETURNING id,name,settings"
                ),
                {
                    "id": uuid7(),
                    "org": org,
                    "actor": actor,
                    "name": body.name,
                    "settings": serialize_settings(body),
                },
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Organization not found.")
        preset = Preset.model_validate(dict(row))
        audit(session, org, actor, preset.id, "PRESET", "PRESET_CREATED")
        return preset


@router.patch("/presets/{preset_id}", response_model=Preset, operation_id="updatePreset")
def update_preset(
    org_id: ResourceId,
    preset_id: ResourceId,
    body: PresetWrite,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Preset:
    org, actor = UUID(org_id), principal.user_id
    with mutation(session):
        get_for_user(session, actor, org)
        row = (
            session.execute(
                text(
                    """UPDATE assets.prompt_presets SET name=:name,settings=CAST(:settings AS jsonb)
            WHERE org_id=:org AND created_by=:actor AND id=:id AND """
                    + _OWNER
                    + " RETURNING id,name,settings"
                ),
                {
                    "id": UUID(preset_id),
                    "org": org,
                    "actor": actor,
                    "name": body.name,
                    "settings": serialize_settings(body),
                },
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Preset not found.")
        preset = Preset.model_validate(dict(row))
        audit(session, org, actor, preset.id, "PRESET", "PRESET_UPDATED")
        return preset


@router.delete("/presets/{preset_id}", status_code=204, operation_id="deletePreset")
def delete_preset(
    org_id: ResourceId,
    preset_id: ResourceId,
    principal: MutationPrincipal,
    session: DatabaseSession,
) -> Response:
    org, actor = UUID(org_id), principal.user_id
    with mutation(session):
        get_for_user(session, actor, org)
        deleted = session.execute(
            text(
                """DELETE FROM assets.prompt_presets WHERE org_id=:org
               AND created_by=:actor AND id=:id AND """
                + _OWNER
                + " RETURNING id"
            ),
            {"id": UUID(preset_id), "org": org, "actor": actor},
        ).scalar_one_or_none()
        if deleted is None:
            raise ApiError(404, "NOT_FOUND", "Preset not found.")
        audit(session, org, actor, UUID(preset_id), "PRESET", "PRESET_DELETED")
    return Response(status_code=204)
