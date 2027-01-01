from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Security
from fastapi.security import APIKeyCookie

from ..errors import ApiError

session_cookie = APIKeyCookie(name="axora_access", scheme_name="cookieAuth", auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_id: UUID


def require_principal(
    _cookie: Annotated[str | None, Security(session_cookie)],
) -> Principal:
    """Fail closed until Phase 6 verifies actual access sessions.

    No configuration, request header or supplied user ID can bypass this boundary.
    Automated tests override the dependency in their isolated app instance only.
    """
    raise ApiError(401, "AUTH_REQUIRED", "Authentication required.")


AuthenticatedPrincipal = Annotated[Principal, Depends(require_principal)]


def require_mutation_principal(
    principal: AuthenticatedPrincipal,
    _csrf: Annotated[str, Header(alias="X-CSRF-Token", max_length=512)],
) -> Principal:
    """Fail closed until Phase 6 verifies Origin and session-bound CSRF.

    A valid-looking header alone must never authorize a mutation.
    Only isolated test applications override this dependency.
    """
    raise ApiError(403, "FORBIDDEN", "CSRF verification unavailable.")


MutationPrincipal = Annotated[Principal, Depends(require_mutation_principal)]
