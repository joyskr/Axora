"""Read-only contract-bound credit projection. No ledger or payment mutations."""

from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal
from ..projects.routes import _OWNER, ResourceId

router = APIRouter(prefix="/api/v1/organizations/{org_id}/credits", tags=["commerce"])


class Balance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paid_available_units: int = Field(ge=0, le=2**63 - 1)
    subscription_available_units: int = Field(ge=0, le=2**63 - 1)
    purchased_available_units: int = Field(ge=0, le=2**63 - 1)
    promotional_available_units: int = Field(ge=0, le=2**63 - 1)
    reserved_units: int = Field(ge=0, le=2**63 - 1)
    frozen_units: int = Field(ge=0, le=2**63 - 1)


def read_balance(session: Session, org: UUID, actor: UUID) -> Balance:
    # Authorization and balance projection share one statement snapshot.
    # Expired unreserved units are never spendable, even before scheduled cleanup.
    row = (
        session.execute(
            text(
                """
            WITH authorized AS (SELECT CAST(:org AS uuid) AS org_id WHERE
            """
                + _OWNER
                + """),
            lots AS (
                SELECT a.id, a.original_kind, a.funding_class,
                       CASE WHEN a.expires_at IS NULL OR a.expires_at > statement_timestamp()
                            THEN b.available_units ELSE 0 END AS available,
                       b.reserved_units, b.frozen_units, b.allocation_id AS projection_id
                FROM commerce.credit_allocations a
                JOIN commerce.credit_wallets w ON w.org_id=a.org_id AND w.id=a.wallet_id
                LEFT JOIN commerce.credit_balances b ON b.org_id=a.org_id AND b.allocation_id=a.id
                WHERE a.org_id=:org
            )
            SELECT count(*) FILTER (WHERE w.id IS NOT NULL) > 0 AS wallet_exists,
                   count(l.id) FILTER (WHERE l.projection_id IS NULL) AS missing,
                   COALESCE(sum(l.available) FILTER
                       (WHERE l.funding_class='PAID'),0) AS paid_available_units,
                   COALESCE(sum(l.available) FILTER
                       (WHERE l.original_kind='SUBSCRIPTION'),0) AS subscription_available_units,
                   COALESCE(sum(l.available) FILTER
                       (WHERE l.original_kind='PURCHASED'),0) AS purchased_available_units,
                   COALESCE(sum(l.available) FILTER
                       (WHERE l.funding_class='PROMOTIONAL'),0) AS promotional_available_units,
                   COALESCE(sum(l.reserved_units),0) AS reserved_units,
                   COALESCE(sum(l.frozen_units),0) AS frozen_units
            FROM authorized z
            LEFT JOIN commerce.credit_wallets w ON w.org_id=z.org_id
            LEFT JOIN lots l ON true
            GROUP BY z.org_id
            """
            ),
            {"org": org, "actor": actor},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Organization not found.")
    values = dict(row)
    wallet_exists = values.pop("wallet_exists")
    missing = values.pop("missing")
    if not wallet_exists or missing:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Credit balance unavailable.")
    return Balance.model_validate(values)


@router.get("/balance", response_model=Balance, operation_id="getCreditBalance")
def get_credit_balance(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    response: Response,
) -> Balance:
    try:
        result = read_balance(session, UUID(org_id), principal.user_id)
        response.headers["Cache-Control"] = "no-store"
        return result
    except SQLAlchemyError, ValidationError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Credit balance unavailable.") from None
