"""Read-side catalog and current paid subscription, following frozen REST contracts."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import UUID7, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from ..identity.auth_boundary import AuthenticatedPrincipal
from ..identity.organizations import _parse_cursor
from ..projects.routes import _OWNER, ResourceId
from .subscription_effective import APPLIED_UPGRADE

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["commerce"])
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Interval = Literal["MONTHLY", "ANNUAL"]


class Price(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    currency: Currency
    amount_minor: int = Field(ge=0, le=2**63 - 1)
    interval: Interval


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    version_id: UUID7
    name: str = Field(max_length=120)
    entitlements: dict[str, Any]
    allocation_units: int = Field(ge=0, le=2**63 - 1)
    allocation_frequency: Literal["MONTHLY", "QUARTERLY", "ANNUAL"]
    prices: list[Price]


class CreditPack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    version_id: UUID7
    units: int = Field(ge=1, le=2**63 - 1)
    amount_minor: int = Field(ge=1, le=2**63 - 1)
    currency: Currency


class PlanPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Plan]
    next_cursor: str | None


class CreditPackPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[CreditPack]
    next_cursor: str | None


class Subscription(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    plan_version_id: UUID7
    status: Literal["PENDING", "ACTIVE", "PAST_DUE", "EXPIRED", "CANCELLED"]
    period_end: datetime | None
    auto_renew: bool


def _catalog_page(
    session: Session, org: UUID, actor: UUID, cursor: str | None, limit: int, *, packs: bool
) -> list[dict[str, Any]]:
    # First select latest effective version, THEN filter by price eligibility.
    # An older price must not reappear because the latest version lacks a regional price.
    source = (
        """
        SELECT p.id,v.id AS version_id,v.credit_units AS units,v.amount_minor,v.currency
        FROM commerce.credit_packs p JOIN LATERAL (
            SELECT id,credit_units,amount_minor,currency,status
            FROM commerce.credit_pack_versions v WHERE v.pack_id=p.id
              AND v.region=a.region AND v.currency=a.currency
              AND v.status IN ('PUBLISHED','ARCHIVED') AND v.effective_at<=statement_timestamp()
            ORDER BY v.effective_at DESC,v.version DESC LIMIT 1
        ) v ON v.status='PUBLISHED'
        WHERE p.archived_at IS NULL
        AND (CAST(:after AS uuid) IS NULL OR p.id>CAST(:after AS uuid))
        ORDER BY p.id LIMIT :limit
        """
        if packs
        else """
        SELECT p.id,v.id AS version_id,v.display_name AS name,v.entitlements,
               v.allocation_units,v.allocation_frequency,prices.items AS prices
        FROM commerce.subscription_plans p JOIN LATERAL (
            SELECT id,display_name,entitlements,allocation_units,allocation_frequency,status
            FROM commerce.plan_versions v WHERE v.plan_id=p.id
              AND v.status IN ('PUBLISHED','ARCHIVED') AND v.effective_at<=statement_timestamp()
            ORDER BY v.effective_at DESC,v.version DESC LIMIT 1
        ) v ON v.status='PUBLISHED'
        JOIN LATERAL (
            SELECT COALESCE(jsonb_agg(jsonb_build_object('id',r.id,'currency',r.currency,
                 'amount_minor',r.amount_minor,'interval',r.billing_interval)
                 ORDER BY r.billing_interval,r.id),'[]'::jsonb) AS items
            FROM commerce.plan_prices r WHERE r.plan_version_id=v.id
              AND r.region=a.region AND r.currency=a.currency
        ) prices ON true
        WHERE p.archived_at IS NULL
        AND (jsonb_array_length(prices.items)>0 OR (p.code='FREE' AND v.allocation_units=0))
        AND (CAST(:after AS uuid) IS NULL OR p.id>CAST(:after AS uuid))
        ORDER BY p.id LIMIT :limit
        """
    )
    rows = (
        session.execute(
            text(
                "WITH authorized AS (SELECT 1 WHERE "
                + _OWNER
                + "), account AS (SELECT b.org_id,b.region,b.currency FROM authorized "
                "LEFT JOIN commerce.billing_accounts b ON b.org_id=:org) "
                "SELECT a.org_id AS account_org,p.* FROM account a LEFT JOIN LATERAL ("
                + source
                + ") p ON a.org_id IS NOT NULL ORDER BY p.id"
            ),
            dict(org=org, actor=actor, after=_parse_cursor(cursor), limit=limit + 1),
        )
        .mappings()
        .all()
    )
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Organization not found.")
    if rows[0]["account_org"] is None:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Billing account unavailable.")
    return [
        {k: v for k, v in row.items() if k != "account_org"}
        for row in rows
        if row["id"] is not None
    ]


@router.get("/plans", operation_id="listPlans", response_model=PlanPage)
def list_plans(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PlanPage:
    try:
        rows = _catalog_page(session, UUID(org_id), principal.user_id, cursor, limit, packs=False)
        items = [Plan.model_validate(r) for r in rows[:limit]]
        response.headers["Cache-Control"] = "no-store"
        return PlanPage(items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None)
    except SQLAlchemyError, ValidationError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Plans unavailable.") from None


@router.get("/credit-packs", operation_id="listCreditPacks", response_model=CreditPackPage)
def list_credit_packs(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> CreditPackPage:
    try:
        rows = _catalog_page(session, UUID(org_id), principal.user_id, cursor, limit, packs=True)
        items = [CreditPack.model_validate(r) for r in rows[:limit]]
        response.headers["Cache-Control"] = "no-store"
        return CreditPackPage(
            items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None
        )
    except SQLAlchemyError, ValidationError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Credit packs unavailable.") from None


@router.get("/subscriptions/current", operation_id="getSubscription", response_model=Subscription)
def get_subscription(
    org_id: ResourceId,
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    response: Response,
) -> Subscription:
    # Paid period's locked version, not today's catalog version.
    try:
        rows = (
            session.execute(
                text(
                    """
            SELECT s.id,CASE WHEN u.id IS NULL THEN p.plan_version_id
                ELSE u.target_plan_version_id END AS plan_version_id,
                s.status,p.ends_at AS period_end,s.auto_renew
            FROM commerce.subscriptions s JOIN commerce.subscription_periods p
              ON s.org_id=p.org_id AND s.id=p.subscription_id
            """
                    + APPLIED_UPGRADE
                    + """
            WHERE s.org_id=:org AND s.status IN ('ACTIVE','PAST_DUE')
              AND p.starts_at<=statement_timestamp() AND p.ends_at>statement_timestamp()
              AND """
                    + _OWNER
                ),
                dict(org=UUID(org_id), actor=principal.user_id),
            )
            .mappings()
            .all()
        )
        if not rows:
            raise ApiError(404, "NOT_FOUND", "Current paid subscription not found.")
        if len(rows) != 1:
            raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Subscription unavailable.")
        response.headers["Cache-Control"] = "no-store"
        return Subscription.model_validate(dict(rows[0]))
    except SQLAlchemyError, ValidationError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Subscription unavailable.") from None
