from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response, Security
from pydantic import UUID7, BaseModel, ConfigDict, Field, SecretStr
from starlette.responses import JSONResponse

from ..errors import ApiError
from .access_tokens import AccessClaims, IssuedAccess, clear_session_cookies, write_session_cookies
from .auth_boundary import (
    AuthenticatedPrincipal,
    MutationPrincipal,
    Principal,
    browser_service,
    cookie_value,
    csrf_header,
    refresh_cookie,
    require_origin,
)
from .browser_sessions import AuthenticatedSession, BrowserSessions, SessionPage
from .organizations import UUID7_PATTERN
from .session_store import SessionCredentials

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
BrowserService = Annotated[BrowserSessions, Depends(browser_service)]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    email: Annotated[str, Field(max_length=254)]
    password: Annotated[SecretStr, Field(max_length=256)]
    mfa_code: Annotated[str, Field(max_length=16)] = ""


def _peer(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _response(
    result: tuple[AuthenticatedSession, SessionCredentials, IssuedAccess],
) -> JSONResponse:
    body, credentials, access = result
    response = JSONResponse(body.model_dump(mode="json"))
    write_session_cookies(response, credentials, access)
    return response


def _claims(principal: Principal) -> AccessClaims:
    if principal.claims is None:
        raise ApiError(401, "AUTH_REQUIRED", "Authentication required.")
    return principal.claims


@router.post("/login", operation_id="login")
def login(body: Login, request: Request, svc: BrowserService) -> JSONResponse:
    require_origin(request, svc)
    result = svc.login(
        peer=_peer(request), email=body.email, password=body.password, mfa_code=body.mfa_code
    )
    if isinstance(result, UUID):
        return JSONResponse(
            {"mfa_required": True, "mfa_challenge_id": str(result)},
            headers={"Cache-Control": "no-store"},
        )
    return _response(result)


@router.post("/refresh", operation_id="refresh")
def refresh(
    request: Request,
    svc: BrowserService,
    _refresh: Annotated[str | None, Security(refresh_cookie)],
    _csrf: Annotated[str, Header(alias="X-CSRF-Token", max_length=512)],
) -> JSONResponse:
    require_origin(request, svc)
    return _response(
        svc.refresh(
            peer=_peer(request),
            refresh=cookie_value(request, "axora_refresh"),
            csrf_cookie=cookie_value(request, "axora_csrf"),
            csrf_header=csrf_header(request),
        )
    )


@router.post("/logout", operation_id="logout", status_code=204)
def logout(request: Request, principal: MutationPrincipal, svc: BrowserService) -> Response:
    claims = _claims(principal)
    svc.revoke(
        claims,
        target=claims.session_id,
        cookie=cookie_value(request, "axora_csrf"),
        header=csrf_header(request),
    )
    response = Response(status_code=204)
    clear_session_cookies(response)
    return response


@router.get("/sessions", operation_id="listSessions")
def sessions(
    principal: AuthenticatedPrincipal,
    svc: BrowserService,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> SessionPage:
    response.headers["Cache-Control"] = "no-store"
    return svc.list(_claims(principal), cursor=cursor, limit=limit)


@router.delete("/sessions/{session_id}", operation_id="revokeSession", status_code=204)
def revoke(
    request: Request,
    principal: MutationPrincipal,
    svc: BrowserService,
    session_id: Annotated[str, Path(pattern=UUID7_PATTERN)],
) -> Response:
    current = svc.revoke(
        _claims(principal),
        target=UUID(session_id),
        cookie=cookie_value(request, "axora_csrf"),
        header=csrf_header(request),
    )
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    if current:
        clear_session_cookies(response)
    return response


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    email: Annotated[str, Field(max_length=254)]


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    token: Annotated[SecretStr, Field(max_length=4096)]
    new_password: Annotated[SecretStr, Field(min_length=12, max_length=256)]


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    challenge_id: UUID7
    code: Annotated[str, Field(max_length=16, strict=True)]


@router.post("/password/forgot", operation_id="forgotPassword", status_code=202)
def forgot(body: EmailRequest, request: Request, svc: BrowserService) -> Response:
    require_origin(request, svc)
    svc.forgot(peer=_peer(request), email=body.email)
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


@router.post("/password/reset", operation_id="resetPassword", status_code=204)
def reset(body: ResetRequest, request: Request, svc: BrowserService) -> Response:
    require_origin(request, svc)
    svc.reset(peer=_peer(request), token=body.token, password=body.new_password)
    response = Response(status_code=204)
    clear_session_cookies(response)
    return response


@router.post("/mfa/setup", operation_id="setupMfa")
def mfa_setup(principal: MutationPrincipal, svc: BrowserService) -> JSONResponse:
    challenge, uri = svc.setup_mfa(_claims(principal))
    return JSONResponse(
        {"challenge_id": str(challenge), "provisioning_uri": uri},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/mfa/verify", operation_id="verifyMfa")
def mfa_verify(body: VerifyRequest, request: Request, svc: BrowserService) -> JSONResponse:
    require_origin(request, svc)
    return _response(
        svc.verify_mfa(peer=_peer(request), challenge=body.challenge_id, code=body.code)
    )
