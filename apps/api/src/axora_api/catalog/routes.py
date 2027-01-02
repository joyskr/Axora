"""Read eligible versioned model metadata; no model execution or activation."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import (
    UUID7,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    StrictInt,
    ValidationError,
)
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..commerce.subscription_effective import APPLIED_UPGRADE
from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal
from ..identity.organizations import _parse_cursor, get_for_user
from ..identity.provisioning import Entitlements, GenerationType
from ..projects.routes import _OWNER, ResourceId

router = APIRouter(prefix="/api/v1/organizations/{org_id}/models", tags=["models"])


class Capability(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    generation_type: GenerationType
    parameter_schema: dict[str, JsonValue]
    max_outputs: Annotated[StrictInt, Field(ge=1, le=2**63 - 1)]
    independent_outputs: StrictBool
    active_cancellation_supported: StrictBool


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    id: UUID7
    version_id: UUID7
    name: str = Field(max_length=120)
    version: str = Field(max_length=120)
    capabilities: list[Capability]
    available: bool


class ModelPage(BaseModel):
    items: list[Model]
    next_cursor: str | None


def effective_entitlements(session: Session, org: UUID, actor: UUID) -> Entitlements:
    """Current paid-period snapshot wins; do not substitute a later plan revision."""
    get_for_user(session, actor, org)
    rows = (
        session.execute(
            text(
                """
        SELECT CASE WHEN u.id IS NULL THEN p.entitlement_snapshot
                    ELSE u.quote_snapshot->'applied_entitlements' END
        FROM commerce.subscription_periods p JOIN commerce.subscriptions s
        ON s.org_id=p.org_id AND s.id=p.subscription_id
        """
                + APPLIED_UPGRADE
                + """
        WHERE p.org_id=:org AND s.status IN ('ACTIVE','PAST_DUE')
          AND p.starts_at<=CURRENT_TIMESTAMP AND p.ends_at>CURRENT_TIMESTAMP
          AND """
                + _OWNER
                + " LIMIT 2"
            ),
            {"org": org, "actor": actor},
        )
        .scalars()
        .all()
    )
    if len(rows) > 1:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Entitlements unavailable.")
    if not rows:
        free = session.execute(
            text(
                """
            SELECT v.entitlements FROM commerce.plan_versions v
            JOIN commerce.subscription_plans p ON p.id=v.plan_id
            WHERE p.code='FREE' AND p.archived_at IS NULL AND v.status='PUBLISHED'
              AND v.effective_at<=CURRENT_TIMESTAMP AND v.allocation_units=0
              AND """
                + _OWNER
                + " ORDER BY v.effective_at DESC,v.version DESC LIMIT 1"
            ),
            {"org": org, "actor": actor},
        ).scalar_one_or_none()
        if free is None:
            raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Entitlements unavailable.")
        rows = [free]
    try:
        return Entitlements.model_validate(rows[0])
    except ValidationError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Entitlements unavailable.") from None


# Conservative eligibility: no unverified, disputed or unresolved restricted licenses.
# Latest effective revision per model is selected without a silent fallback after revocation.
_ELIGIBLE = (
    """
SELECT m.id,v.id AS version_id,v.display_name AS name,v.version,v.capabilities
FROM catalog.model_versions v JOIN catalog.ai_models m ON v.model_id=m.id
WHERE m.enabled AND v.enabled AND v.status='PUBLISHED'
  AND v.effective_at<=CURRENT_TIMESTAMP
  AND NOT EXISTS (SELECT 1 FROM catalog.model_versions newer
      WHERE newer.model_id=v.model_id AND newer.status='PUBLISHED'
        AND newer.effective_at<=CURRENT_TIMESTAMP
        AND (newer.effective_at,newer.config_version)>(v.effective_at,v.config_version))
  AND EXISTS (SELECT 1 FROM catalog.model_licenses l WHERE l.model_version_id=v.id)
  AND NOT EXISTS (SELECT 1 FROM catalog.model_licenses l WHERE l.model_version_id=v.id
        AND (l.approval_status<>'APPROVED' OR l.verified_at IS NULL
             OR l.verified_at>CURRENT_TIMESTAMP OR l.verified_by IS NULL
             OR l.restrictions IS DISTINCT FROM '{}'::jsonb))
  AND EXISTS (SELECT 1 FROM catalog.model_workflows w
      JOIN catalog.model_resource_profiles r ON r.workflow_id=w.id
        AND r.model_version_id=w.model_version_id
      WHERE w.model_version_id=v.id AND w.enabled)
  AND v.id=ANY(CAST(:allowed AS uuid[])) AND
"""
    + _OWNER
)


def catalog_page(
    session: Session,
    org: UUID,
    actor: UUID,
    cursor: str | None,
    limit: int,
    version: UUID | None = None,
) -> ModelPage:
    entitlements = effective_entitlements(session, org, actor)
    after = _parse_cursor(cursor)
    params = {
        "org": org,
        "actor": actor,
        "allowed": entitlements.model_version_ids,
        "after": after,
        "version": version,
    }
    # Entitlement list is bounded by approved plan config. Apply capability filtering
    # before pagination (no empty pages caused by filtering after LIMIT).
    rows = session.execute(
        text(
            _ELIGIBLE
            + """ AND (CAST(:version AS uuid) IS NULL OR v.id=:version)
        AND (CAST(:after AS uuid) IS NULL OR v.id>:after) ORDER BY v.id"""
        ),
        params,
    ).mappings()
    items: list[Model] = []
    for row in rows:
        try:
            # Metadata eligibility is not operational availability. Until the
            # execution/activation stack is approved, all models remain unavailable.
            model = Model.model_validate({**row, "available": False})
            types = [c.generation_type for c in model.capabilities]
            if len(types) != len(set(types)):
                raise ValueError("Duplicate capability")
            model.capabilities = [
                c.model_copy(
                    update={"max_outputs": min(c.max_outputs, entitlements.max_paid_outputs)}
                )
                for c in model.capabilities
                if c.generation_type in entitlements.generator_types
            ]
            if model.capabilities:
                items.append(model)
        except ValidationError, ValueError:
            # Bad configuration is never surfaced as a usable capability.
            continue
        if len(items) > limit:
            break
    return ModelPage(
        items=items[:limit],
        next_cursor=str(items[limit - 1].version_id) if len(items) > limit else None,
    )


@router.get("", response_model=ModelPage, operation_id="listModels")
def list_models(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ModelPage:
    try:
        return catalog_page(session, UUID(org_id), principal.user_id, cursor, limit)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.get("/{model_version_id}", response_model=Model, operation_id="getModel")
def get_model(
    org_id: ResourceId,
    model_version_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
) -> Model:
    try:
        page = catalog_page(
            session, UUID(org_id), principal.user_id, None, 1, UUID(model_version_id)
        )
        if not page.items:
            raise ApiError(404, "NOT_FOUND", "Model not found.")
        return page.items[0]
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None
