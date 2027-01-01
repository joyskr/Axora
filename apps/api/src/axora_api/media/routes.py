"""Read-only frozen media registry and quota operations. No object URL exposure."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import UUID7, BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal
from ..identity.organizations import _parse_cursor, get_for_user
from ..projects.routes import _OWNER, ResourceId

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["media"])
Status = Literal[
    "UPLOADING",
    "QUARANTINED",
    "ACTIVE",
    "EXPIRED",
    "DELETION_REQUESTED",
    "DELETING",
    "DELETED",
]


class Media(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    kind: Literal["IMAGE", "VIDEO", "AUDIO"]
    origin: Literal["UPLOAD", "GENERATED"]
    status: Status
    size_bytes: int = Field(ge=0)
    expires_at: datetime | None
    created_at: datetime
    favorite: bool
    saved: bool


class MediaPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Media]
    next_cursor: str | None


class StorageUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    used_bytes: int = Field(ge=0)
    reserved_bytes: int = Field(ge=0)
    quota_bytes: int = Field(ge=0)
    over_quota: bool
    grace_deadline: datetime | None = None


# Show pending/quarantined metadata to its owner but never provide transfer access.
# Expired/deleting/deleted entries cannot surface through the normal registry.
_MEDIA = (
    """
SELECT a.id,a.kind,a.origin,a.status,a.expires_at,a.created_at,
    COALESCE((SELECT SUM(o.size_bytes) FROM assets.media_objects o
              WHERE o.org_id=a.org_id AND o.asset_id=a.id AND o.deleted_at IS NULL),0)
        AS size_bytes,
    EXISTS (SELECT 1 FROM assets.media_favorites f
            WHERE f.org_id=a.org_id AND f.asset_id=a.id AND f.user_id=:actor) AS favorite,
    EXISTS (SELECT 1 FROM assets.library_assets l
            WHERE l.org_id=a.org_id AND l.asset_id=a.id) AS saved
FROM assets.media_assets a
WHERE a.org_id=:org AND a.status IN ('UPLOADING','QUARANTINED','ACTIVE')
  AND a.deleted_at IS NULL AND (a.expires_at IS NULL OR a.expires_at>clock_timestamp())
  AND """
    + _OWNER
)


def read_media(session: Session, org: UUID, user: UUID, asset: UUID) -> Media:
    get_for_user(session, user, org)
    row = (
        session.execute(
            text(_MEDIA + " AND a.id=:asset"), {"org": org, "actor": user, "asset": asset}
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Media not found.")
    return Media.model_validate(dict(row))


@router.get("/media", response_model=MediaPage, operation_id="listMedia")
def list_media(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> MediaPage:
    try:
        org = UUID(org_id)
        get_for_user(session, principal.user_id, org)
        after = _parse_cursor(cursor)
        rows = (
            session.execute(
                text(
                    _MEDIA
                    + """ AND (CAST(:after AS uuid) IS NULL OR a.id>CAST(:after AS uuid))
                              ORDER BY a.id LIMIT :limit"""
                ),
                {"org": org, "actor": principal.user_id, "after": after, "limit": limit + 1},
            )
            .mappings()
            .all()
        )
        items = [Media.model_validate(dict(row)) for row in rows[:limit]]
        return MediaPage(items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.get("/media/{asset_id}", response_model=Media, operation_id="getMedia")
def get_media(
    org_id: ResourceId,
    asset_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
) -> Media:
    try:
        return read_media(session, UUID(org_id), principal.user_id, UUID(asset_id))
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.get("/storage", response_model=StorageUsage, operation_id="getStorageUsage")
def get_storage_usage(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
) -> StorageUsage:
    try:
        org = UUID(org_id)
        get_for_user(session, principal.user_id, org)
        row = (
            session.execute(
                text(
                    """SELECT used_bytes,reserved_bytes,quota_bytes,
                      used_bytes::numeric+reserved_bytes::numeric>quota_bytes AS over_quota
                    FROM assets.storage_usage WHERE org_id=:org AND """
                    + _OWNER
                ),
                {"org": org, "actor": principal.user_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Storage account not found.")
        return StorageUsage.model_validate(dict(row))
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None
