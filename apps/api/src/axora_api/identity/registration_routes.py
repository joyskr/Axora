"""D-104 routes; legacy register is intentionally not mounted."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.responses import JSONResponse

from ..errors import ApiError
from .registration import RegistrationService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    email: Annotated[str, Field(max_length=254)]


class Registration(EmailRequest):
    password: Annotated[SecretStr, Field(min_length=12, max_length=256)]
    # Omission is allowed; explicit null is not in the approved schema.
    display_name: Annotated[str, Field(max_length=120)] = ""
    terms_version: Annotated[str, Field(max_length=40)]


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    token: Annotated[SecretStr, Field(max_length=4096)]


def service(request: Request) -> RegistrationService:
    selected = getattr(request.app.state, "registration", None)
    if not isinstance(selected, RegistrationService):
        raise ApiError(503, "TEMPORARILY_UNAVAILABLE", "Registration unavailable.")
    if request.headers.getlist("origin") != [selected.origin]:
        raise ApiError(403, "FORBIDDEN", "Origin not permitted.")
    return selected


RegistrationDependency = Annotated[RegistrationService, Depends(service)]


def peer(request: Request) -> str:
    # No forwarded-header trust at this boundary.
    return request.client.host if request.client is not None else "unknown"


@router.post("/registration-requests", operation_id="createRegistrationRequest", status_code=202)
def register(body: Registration, request: Request, svc: RegistrationDependency) -> JSONResponse:
    svc.register(
        peer=peer(request),
        email=body.email,
        password=body.password,
        display_name=body.display_name or None,
        terms_version=body.terms_version,
    )
    return JSONResponse(
        {"verification_required": True}, status_code=202, headers={"Cache-Control": "no-store"}
    )


@router.post("/resend-verification", operation_id="resendVerification", status_code=202)
def resend(body: EmailRequest, request: Request, svc: RegistrationDependency) -> Response:
    svc.resend(peer=peer(request), email=body.email)
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


@router.post("/verify-email", operation_id="verifyEmail", status_code=204)
def verify(body: TokenRequest, request: Request, svc: RegistrationDependency) -> Response:
    svc.verify(peer=peer(request), token=body.token)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
