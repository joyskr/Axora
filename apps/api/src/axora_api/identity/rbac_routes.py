from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..errors import ApiError
from .access_tokens import AccessClaims
from .auth_boundary import (
    AuthenticatedPrincipal,
    MutationPrincipal,
    Principal,
    cookie_value,
    csrf_header,
)
from .organizations import UUID7_PATTERN
from .rbac import AdminUserPage, RbacService

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def service(request: Request) -> RbacService:
    selected = getattr(request.app.state, "rbac", None)
    if not isinstance(selected, RbacService):
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Authorization unavailable.")
    return selected


RbacDependency = Annotated[RbacService, Depends(service)]


def claims(principal: Principal) -> AccessClaims:
    if principal.claims is None:
        raise ApiError(401, "AUTH_REQUIRED", "Authentication required.")
    return principal.claims


class RoleAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    role_code: Literal[
        "SUPPORT_AGENT", "CONTENT_MODERATOR", "FINANCE_ADMIN", "TECHNICAL_ADMIN", "SUPER_ADMIN"
    ]
    reason: Annotated[str, Field(max_length=1000)]
    enabled: bool


@router.get("/users", operation_id="adminUsers")
def users(
    principal: AuthenticatedPrincipal,
    svc: RbacDependency,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AdminUserPage:
    response.headers["Cache-Control"] = "no-store"
    return svc.users(claims(principal), cursor, limit)


@router.put("/users/{user_id}/roles", operation_id="adminAssignRole", status_code=204)
def assign(
    body: RoleAssignment,
    request: Request,
    principal: MutationPrincipal,
    svc: RbacDependency,
    user_id: Annotated[str, Path(pattern=UUID7_PATTERN)],
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
) -> Response:
    svc.assign(
        claims(principal),
        target=UUID(user_id),
        role=body.role_code,
        enabled=body.enabled,
        reason=body.reason,
        key=key,
        csrf_cookie=cookie_value(request, "axora_csrf") or "",
        csrf_header=csrf_header(request) or "",
    )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
