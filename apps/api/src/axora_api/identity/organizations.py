from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query
from pydantic import UUID7, BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import DatabaseSession
from ..errors import ApiError
from .auth_boundary import AuthenticatedPrincipal

UUID7_PATTERN = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-7[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"
)
router = APIRouter(prefix="/api/v1/organizations", tags=["account"])


class Organization(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID7
    name: str = Field(max_length=120)
    kind: Literal["PERSONAL", "BUSINESS"]
    role: Literal["OWNER", "ADMIN", "EDITOR", "VIEWER", "BILLING_MANAGER"]


class OrganizationPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Organization]
    next_cursor: str | None


# D-057: no business/team organization activation or additional member permissions yet.
# Every query checks active identity, ownership, active membership and tenant scope.
_AUTHORIZED = """
SELECT o.id, o.name, o.kind, m.role
FROM iam.organizations AS o
JOIN iam.organization_members AS m ON m.org_id = o.id
JOIN iam.users AS u ON u.id = m.user_id
WHERE u.id = :user_id AND u.status = 'ACTIVE'
  AND m.active AND m.role = 'OWNER' AND o.owner_user_id = u.id
  AND o.kind = 'PERSONAL' AND o.status = 'ACTIVE'
"""


def _parse_cursor(cursor: str | None) -> UUID | None:
    if cursor is None:
        return None
    # Opaque, validated keyset cursor. Authorization is re-evaluated for every page.
    try:
        value = UUID(cursor)
        if value.version != 7 or str(value) != cursor:
            raise ValueError
        return value
    except ValueError:
        raise ApiError(422, "VALIDATION_FAILED", "Invalid organization cursor.") from None


def list_for_user(
    session: Session, user_id: UUID, limit: int, cursor: str | None
) -> OrganizationPage:
    after = _parse_cursor(cursor)
    rows = (
        session.execute(
            text(
                _AUTHORIZED
                + " AND (CAST(:after AS uuid) IS NULL OR o.id > CAST(:after AS uuid))"
                + " ORDER BY o.id LIMIT :limit"
            ),
            {"user_id": user_id, "after": after, "limit": limit + 1},
        )
        .mappings()
        .all()
    )
    items = [Organization.model_validate(dict(row)) for row in rows[:limit]]
    return OrganizationPage(
        items=items, next_cursor=str(items[-1].id) if len(rows) > limit else None
    )


def get_for_user(session: Session, user_id: UUID, org_id: UUID) -> Organization:
    row = (
        session.execute(
            text(_AUTHORIZED + " AND o.id = :org_id"),
            {"user_id": user_id, "org_id": org_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        # No distinction between missing and unauthorized tenant IDs.
        raise ApiError(404, "NOT_FOUND", "Organization not found.")
    return Organization.model_validate(dict(row))


@router.get("", response_model=OrganizationPage, operation_id="listOrganizations")
def list_organizations(
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> OrganizationPage:
    try:
        return list_for_user(session, principal.user_id, limit, cursor)
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None


@router.get("/{org_id}", response_model=Organization, operation_id="getOrganization")
def get_organization(
    principal: AuthenticatedPrincipal,
    session: DatabaseSession,
    org_id: Annotated[str, Path(pattern=UUID7_PATTERN)],
) -> Organization:
    try:
        return get_for_user(session, principal.user_id, UUID(org_id))
    except SQLAlchemyError:
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Database unavailable.") from None
