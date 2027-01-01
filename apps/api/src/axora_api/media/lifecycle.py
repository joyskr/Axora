"""Internal staged upload lifecycle. No public upload grants or scan approval yet."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid7

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..identity.organizations import get_for_user
from .storage import ObjectRef, PrivateStorage, StorageFailure


@dataclass(frozen=True)
class UploadPolicy:
    # Explicit deployment configuration, not a commercial default.
    allowed_types: dict[str, str]
    max_bytes: int
    abandoned_seconds: int

    def __post_init__(self) -> None:
        if not 1 <= self.max_bytes <= 2**63 - 1 or not 1 <= self.abandoned_seconds <= 86400:
            raise ValueError("Invalid upload policy")
        if not self.allowed_types or any(
            not k or len(k) > 120 or v not in ("IMAGE", "VIDEO")
            for k, v in self.allowed_types.items()
        ):
            raise ValueError("Invalid MIME policy")


@dataclass(frozen=True)
class Reservation:
    upload_id: UUID
    asset_id: UUID
    expires_at: datetime


def reserve_upload(
    session: Session,
    user: UUID,
    org: UUID,
    kind: Literal["IMAGE", "VIDEO"],
    content_type: str,
    expected_bytes: int,
    checksum: str | None,
    policy: UploadPolicy,
) -> Reservation:
    """Caller owns transaction; do not publish transfer ability before commit."""
    get_for_user(session, user, org)
    if (
        policy.allowed_types.get(content_type) != kind
        or not 1 <= expected_bytes <= policy.max_bytes
        or (checksum is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", checksum))
    ):
        raise ApiError(422, "VALIDATION_FAILED", "Upload metadata invalid.")
    # Atomic conditional UPDATE serializes concurrent quota claims. Numeric casts
    # prevent bigint overflow from an invalid or nearly-full quota projection.
    reserved = session.execute(
        text("""
            UPDATE assets.storage_usage SET reserved_bytes=reserved_bytes+:size,
                revision=revision+1
            WHERE org_id=:org AND used_bytes::numeric+reserved_bytes::numeric+:size<=quota_bytes
            RETURNING org_id
        """),
        {"org": org, "size": expected_bytes},
    ).scalar_one_or_none()
    if reserved is None:
        raise ApiError(409, "STORAGE_QUOTA_EXCEEDED", "Insufficient storage quota.")
    get_for_user(session, user, org)
    asset, upload = uuid7(), uuid7()
    ref = ObjectRef(org, asset)
    session.execute(
        text("""
        INSERT INTO assets.media_assets(id,org_id,kind,origin,status)
        VALUES (:id,:org,:kind,'UPLOAD','UPLOADING')
        """),
        {"id": asset, "org": org, "kind": kind},
    )
    session.execute(
        text("""
        INSERT INTO assets.media_objects
            (id,org_id,asset_id,object_key,variant,size_bytes,content_type,checksum)
        VALUES (:id,:org,:asset,:key,'ORIGINAL',:size,:type,:checksum)
        """),
        {
            "id": uuid7(),
            "org": org,
            "asset": asset,
            "key": ref.key,
            "size": expected_bytes,
            "type": content_type,
            "checksum": checksum.lower() if checksum else None,
        },
    )
    deadline = session.execute(
        text("""
        INSERT INTO assets.upload_sessions(id,org_id,asset_id,expected_bytes,status,expires_at)
        VALUES (:id,:org,:asset,:size,'OPEN',clock_timestamp()+:ttl*interval '1 second')
        RETURNING expires_at
        """),
        {
            "id": upload,
            "org": org,
            "asset": asset,
            "size": expected_bytes,
            "ttl": policy.abandoned_seconds,
        },
    ).scalar_one()
    return Reservation(upload, asset, deadline)


def _locked_upload(session: Session, org: UUID, upload: UUID) -> RowMapping:
    row = (
        session.execute(
            text("""
        SELECT u.asset_id,u.expected_bytes,u.status AS upload_status,
               u.expires_at<=clock_timestamp() AS expired,
               a.status AS asset_status,o.object_key,o.checksum
        FROM assets.upload_sessions u
        JOIN assets.media_assets a ON a.org_id=u.org_id AND a.id=u.asset_id
        JOIN assets.media_objects o ON o.org_id=a.org_id AND o.asset_id=a.id
        WHERE u.org_id=:org AND u.id=:upload AND o.variant='ORIGINAL'
        FOR UPDATE OF u,a,o
        """),
            {"org": org, "upload": upload},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Upload not found.")
    return row


def ingest_upload(
    session: Session,
    storage: PrivateStorage,
    user: UUID,
    org: UUID,
    upload: UUID,
    chunks: Iterable[bytes],
) -> None:
    """Trusted development transfer only. Row lock serializes expiry and transfer."""
    get_for_user(session, user, org)
    row = _locked_upload(session, org, upload)
    if row["expired"] or row["upload_status"] != "OPEN" or row["asset_status"] != "UPLOADING":
        raise ApiError(409, "STATE_CONFLICT", "Upload not writable.")
    ref = ObjectRef(org, row["asset_id"])
    if row["object_key"] != ref.key:
        raise ApiError(409, "STATE_CONFLICT", "Object identity invalid.")
    get_for_user(session, user, org)
    try:
        storage.put(ref, chunks, row["expected_bytes"])
    except StorageFailure:
        raise ApiError(422, "VALIDATION_FAILED", "Object transfer failed.") from None


def complete_upload(
    session: Session,
    storage: PrivateStorage,
    user: UUID,
    org: UUID,
    upload: UUID,
    checksum: str | None = None,
) -> UUID:
    """Verify actual server-observed bytes and digest, settle quota and quarantine.

    No scan/moderation result is fabricated; only a future trusted scanner may activate.
    """
    get_for_user(session, user, org)
    row = _locked_upload(session, org, upload)
    if row["upload_status"] == "COMPLETED" and row["asset_status"] == "QUARANTINED":
        if checksum is not None and checksum.lower() != row["checksum"]:
            raise ApiError(409, "STATE_CONFLICT", "Upload checksum differs.")
        return UUID(str(row["asset_id"]))
    if row["expired"] or row["upload_status"] != "OPEN" or row["asset_status"] != "UPLOADING":
        raise ApiError(409, "STATE_CONFLICT", "Upload not completable.")
    ref = ObjectRef(org, row["asset_id"])
    if row["object_key"] != ref.key:
        raise ApiError(409, "STATE_CONFLICT", "Object identity invalid.")
    try:
        info = storage.inspect(ref, row["expected_bytes"])
    except StorageFailure:
        raise ApiError(409, "STATE_CONFLICT", "Uploaded object unavailable.") from None
    if (
        info.size != row["expected_bytes"]
        or (row["checksum"] is not None and row["checksum"] != info.sha256)
        or (checksum is not None and checksum.lower() != info.sha256)
    ):
        raise ApiError(422, "VALIDATION_FAILED", "Object verification failed.")
    get_for_user(session, user, org)
    params = {
        "org": org,
        "asset": ref.asset,
        "upload": upload,
        "size": info.size,
        "checksum": info.sha256,
    }
    settled = session.execute(
        text("""
        UPDATE assets.storage_usage SET reserved_bytes=reserved_bytes-:size,
            used_bytes=used_bytes+:size,revision=revision+1
        WHERE org_id=:org AND reserved_bytes>=:size RETURNING org_id
        """),
        params,
    ).scalar_one_or_none()
    if settled is None:
        raise ApiError(409, "STATE_CONFLICT", "Storage reservation unavailable.")
    session.execute(
        text("""
        UPDATE assets.media_objects SET checksum=:checksum,size_bytes=:size
        WHERE org_id=:org AND asset_id=:asset AND variant='ORIGINAL'
        """),
        params,
    )
    session.execute(
        text("""
        UPDATE assets.media_assets SET status='QUARANTINED' WHERE org_id=:org AND id=:asset
        """),
        params,
    )
    session.execute(
        text("""
        UPDATE assets.upload_sessions SET status='COMPLETED',completed_at=clock_timestamp()
        WHERE org_id=:org AND id=:upload
        """),
        params,
    )
    return ref.asset


def expire_abandoned_upload(
    session: Session,
    storage: PrivateStorage,
    org: UUID,
    upload: UUID,
) -> bool:
    """Internal cleanup of expired OPEN uploads only, not live/generated media."""
    # A completed cleanup is idempotently detected before any storage operation.
    existing = session.execute(
        text("""
        SELECT status FROM assets.upload_sessions WHERE org_id=:org AND id=:upload
        """),
        {"org": org, "upload": upload},
    ).scalar_one_or_none()
    if existing == "EXPIRED":
        return False
    row = _locked_upload(session, org, upload)
    if not row["expired"] or row["upload_status"] != "OPEN" or row["asset_status"] != "UPLOADING":
        return False
    ref = ObjectRef(org, row["asset_id"])
    if row["object_key"] != ref.key:
        raise ApiError(409, "STATE_CONFLICT", "Object identity invalid.")
    # Fail closed on active references or a hold. No quota is released until deletion succeeds.
    blocked = session.execute(
        text("""
        SELECT EXISTS(SELECT 1 FROM jobs.job_assets WHERE org_id=:org AND asset_id=:asset)
            OR EXISTS(SELECT 1 FROM assets.project_assets WHERE org_id=:org AND asset_id=:asset)
            OR EXISTS(SELECT 1 FROM assets.library_assets WHERE org_id=:org AND asset_id=:asset)
            OR EXISTS(SELECT 1 FROM ops.retention_holds
                WHERE org_id=:org AND target_id=:asset AND released_at IS NULL
                   AND (until_at IS NULL OR until_at>clock_timestamp()))
        """),
        {"org": org, "asset": ref.asset},
    ).scalar_one()
    if blocked:
        return False
    try:
        storage.remove(ref)
    except StorageFailure:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Storage cleanup unavailable.") from None
    params = {"org": org, "asset": ref.asset, "upload": upload, "size": row["expected_bytes"]}
    released = session.execute(
        text("""
        UPDATE assets.storage_usage SET reserved_bytes=reserved_bytes-:size,revision=revision+1
        WHERE org_id=:org AND reserved_bytes>=:size RETURNING org_id
        """),
        params,
    ).scalar_one_or_none()
    if released is None:
        raise ApiError(409, "STATE_CONFLICT", "Storage reservation unavailable.")
    session.execute(
        text("""
        UPDATE assets.media_objects SET deleted_at=clock_timestamp()
        WHERE org_id=:org AND asset_id=:asset AND variant='ORIGINAL'
        """),
        params,
    )
    session.execute(
        text("""
        UPDATE assets.media_assets SET status='DELETED',deleted_at=clock_timestamp()
        WHERE org_id=:org AND id=:asset
        """),
        params,
    )
    session.execute(
        text("""
        UPDATE assets.upload_sessions SET status='EXPIRED' WHERE org_id=:org AND id=:upload
        """),
        params,
    )
    return True
