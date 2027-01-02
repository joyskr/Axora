from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request, Security
from fastapi.security import APIKeyCookie

from ..errors import ApiError
from .access_tokens import AccessClaims
from .browser_sessions import BrowserSessions

session_cookie = APIKeyCookie(name="axora_access", scheme_name="cookieAuth", auto_error=False)
refresh_cookie = APIKeyCookie(name="axora_refresh", scheme_name="refreshCookie", auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    claims: AccessClaims | None = None


def browser_service(request: Request) -> BrowserSessions:
    selected = getattr(request.app.state, "browser_sessions", None)
    if not isinstance(selected, BrowserSessions):
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Authentication unavailable.")
    return selected


def cookie_value(request: Request, name: str) -> str | None:
    # Reject cookie tossing/ambiguous credentials instead of taking first/last.
    count = sum(
        part.strip().partition("=")[0].strip() == name
        for header in request.headers.getlist("cookie")
        for part in header.split(";")
    )
    return request.cookies.get(name) if count == 1 else None


def csrf_header(request: Request) -> str | None:
    values = request.headers.getlist("x-csrf-token")
    return values[0] if len(values) == 1 else None


def require_origin(request: Request, svc: BrowserSessions) -> None:
    if request.headers.getlist("origin") != [svc.origin]:
        raise ApiError(403, "FORBIDDEN", "Origin not permitted.")


def require_principal(
    request: Request,
    _cookie: Annotated[str | None, Security(session_cookie)],
) -> Principal:
    # Default app remains fail closed without a deliberately injected service.
    selected = getattr(request.app.state, "browser_sessions", None)
    if not isinstance(selected, BrowserSessions):
        raise ApiError(401, "AUTH_REQUIRED", "Authentication required.")
    claims = selected.authenticate(cookie_value(request, "axora_access"))
    return Principal(claims.user_id, claims)


AuthenticatedPrincipal = Annotated[Principal, Depends(require_principal)]


def require_mutation_principal(
    request: Request,
    principal: AuthenticatedPrincipal,
    _csrf: Annotated[str, Header(alias="X-CSRF-Token", max_length=512)],
) -> Principal:
    selected = getattr(request.app.state, "browser_sessions", None)
    if not isinstance(selected, BrowserSessions) or principal.claims is None:
        raise ApiError(403, "FORBIDDEN", "CSRF verification unavailable.")
    require_origin(request, selected)
    selected.csrf(principal.claims, cookie_value(request, "axora_csrf"), csrf_header(request))
    return principal


MutationPrincipal = Annotated[Principal, Depends(require_mutation_principal)]
