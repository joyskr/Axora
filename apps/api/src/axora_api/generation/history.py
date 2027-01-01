"""Read-only canonical job snapshots. Never return raw prompts, worker refs or URLs."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import UUID7, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal
from ..identity.organizations import _parse_cursor, get_for_user
from ..projects.routes import _OWNER, ResourceId

router = APIRouter(prefix="/api/v1/organizations/{org_id}/generations", tags=["generation"])
Status = Literal[
    "QUEUED",
    "WAITING_FOR_GPU",
    "IN_PROGRESS",
    "RETRY_SCHEDULED",
    "CANCEL_REQUESTED",
    "FINALIZING",
    "COMPLETED",
    "PARTIALLY_COMPLETED",
    "FAILED",
    "CANCELLED",
]
Stage = Literal[
    "PROVISIONING",
    "LOADING_MODEL",
    "INFERENCE",
    "POST_PROCESSING",
    "UPLOADING",
    "MODERATING",
    "ATTESTING_RESULT",
]
ErrorCode = Literal[
    "INVALID_REQUEST",
    "VALIDATION_FAILED",
    "AUTH_REQUIRED",
    "SESSION_REVOKED",
    "FORBIDDEN",
    "NOT_FOUND",
    "IDEMPOTENCY_CONFLICT",
    "REQUEST_IN_PROGRESS",
    "INSUFFICIENT_CREDITS",
    "FUNDING_INELIGIBLE",
    "QUOTE_EXPIRED",
    "QUOTE_USED",
    "BULK_NOT_ALLOWED",
    "MODEL_UNAVAILABLE",
    "UNSUPPORTED_PARAMETER",
    "STORAGE_QUOTA_EXCEEDED",
    "DOWNGRADE_STORAGE_BLOCKED",
    "CONCURRENCY_LIMIT",
    "JOB_NOT_CANCELLABLE",
    "MODERATION_REJECTED",
    "ACCOUNT_RESTRICTED",
    "PAYMENT_UNVERIFIED",
    "STATE_CONFLICT",
    "RATE_LIMITED",
    "TEMPORARILY_UNAVAILABLE",
    "INTERNAL_ERROR",
]


class JobOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    output_no: int = Field(ge=0)
    status: Literal["PENDING", "SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED"]
    asset_id: UUID7 | None
    charged_units: int = Field(ge=0)


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    quote_id: UUID7
    status: Status
    stage: Stage | None
    progress_percent: float | None = Field(ge=0, le=100)
    reserved_credit_units: int = Field(ge=0)
    charged_credit_units: int | None = Field(ge=0)
    can_cancel: bool
    outputs: list[JobOutput]
    revision: int = Field(ge=0)
    accepted_at: datetime
    terminal_at: datetime | None
    error_code: ErrorCode | None


class JobPage(BaseModel):
    items: list[Job]
    next_cursor: str | None


# Single MVCC statement has a consistent job/outputs/reservation/attempt snapshot.
# Only canonical terminal successful output references that remain accessible are returned.
# Cancellation is not exposed until the mutation and settlement services exist.
_HISTORY = (
    """
SELECT j.id,j.quote_id,j.status,j.revision,j.accepted_at,j.terminal_at,
       j.settled_units AS charged_credit_units,
       CASE WHEN r.status='ACTIVE' THEN r.reserved_units
            WHEN r.status IS NOT NULL THEN 0 ELSE NULL END AS reserved_credit_units,
       false AS can_cancel,
       CASE WHEN j.status IN ('WAITING_FOR_GPU','IN_PROGRESS','CANCEL_REQUESTED','FINALIZING')
            THEN att.stage ELSE NULL END AS stage,
       CASE WHEN j.status IN ('WAITING_FOR_GPU','IN_PROGRESS','CANCEL_REQUESTED','FINALIZING')
            THEN progress.progress ELSE NULL END AS progress_percent,
       CASE WHEN j.status IN ('FAILED','PARTIALLY_COMPLETED') THEN
           CASE WHEN err.code IN ('MODEL_UNAVAILABLE','MODERATION_REJECTED','ACCOUNT_RESTRICTED',
                  'STORAGE_QUOTA_EXCEEDED','TEMPORARILY_UNAVAILABLE','INTERNAL_ERROR')
                THEN err.code WHEN err.code IS NOT NULL THEN 'INTERNAL_ERROR' END
            END AS error_code,
       COALESCE(o.outputs,'[]'::jsonb) AS outputs
FROM jobs.generation_jobs j
LEFT JOIN commerce.credit_reservations r ON r.org_id=j.org_id AND r.job_id=j.id
LEFT JOIN LATERAL (
    SELECT a.id,a.stage FROM jobs.generation_attempts a
    WHERE a.org_id=j.org_id AND a.job_id=j.id AND a.status IN ('ASSIGNED','RUNNING')
    ORDER BY a.attempt_no DESC LIMIT 1
) att ON true
LEFT JOIN LATERAL (
    SELECT p.progress FROM jobs.job_progress_events p
    WHERE p.org_id=j.org_id AND p.attempt_id=att.id AND p.stage=att.stage
    ORDER BY p.sequence DESC LIMIT 1
) progress ON true
LEFT JOIN LATERAL (
    SELECT e.code FROM jobs.job_errors e WHERE e.org_id=j.org_id AND e.job_id=j.id
    ORDER BY e.occurred_at DESC,e.id DESC LIMIT 1
) err ON true
LEFT JOIN LATERAL (
    SELECT jsonb_agg(jsonb_build_object(
       'output_no',x.output_no,'status',x.status,'charged_units',x.charge_units,
       'asset_id',CASE WHEN j.status IN ('COMPLETED','PARTIALLY_COMPLETED')
          AND x.status='SUCCEEDED' AND m.status='ACTIVE' AND m.deleted_at IS NULL
          AND m.origin='GENERATED' AND m.expires_at>CURRENT_TIMESTAMP
          THEN m.id ELSE NULL END) ORDER BY x.output_no) AS outputs
    FROM jobs.job_outputs x LEFT JOIN assets.media_assets m ON m.org_id=x.org_id AND m.id=x.asset_id
    WHERE x.org_id=j.org_id AND x.job_id=j.id
) o ON true
WHERE j.org_id=:org AND j.requester_id=:actor AND
"""
    + _OWNER
)


def history_page(
    session: Session,
    org: UUID,
    actor: UUID,
    cursor: str | None,
    limit: int,
    job: UUID | None = None,
) -> JobPage:
    try:
        get_for_user(session, actor, org)
        rows = (
            session.execute(
                text(
                    _HISTORY
                    + """ AND (CAST(:after AS uuid) IS NULL OR j.id<CAST(:after AS uuid))
            AND (CAST(:job AS uuid) IS NULL OR j.id=:job)
            ORDER BY j.id DESC LIMIT :limit"""
                ),
                {
                    "org": org,
                    "actor": actor,
                    "after": _parse_cursor(cursor),
                    "job": job,
                    "limit": limit + 1,
                },
            )
            .mappings()
            .all()
        )
        items = [Job.model_validate(dict(row)) for row in rows[:limit]]
        return JobPage(items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None)
    except SQLAlchemyError, ValidationError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Job history unavailable.") from None


@router.get("", operation_id="listGenerations", response_model=JobPage)
def list_generations(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> JobPage:
    return history_page(session, UUID(org_id), principal.user_id, cursor, limit)


@router.get("/{job_id}", operation_id="getGeneration", response_model=Job)
def get_generation(
    org_id: ResourceId,
    job_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
) -> Job:
    result = history_page(session, UUID(org_id), principal.user_id, None, 1, UUID(job_id))
    if not result.items:
        raise ApiError(404, "NOT_FOUND", "Job not found.")
    return result.items[0]
