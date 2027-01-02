"""Browser access JWT helper. No HTTP authentication is activated by this module."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pydantic import SecretStr
from starlette.responses import Response

from .session_store import SessionCredentials

_ISSUER = "axora"
_AUDIENCE = "axora-browser"
_ACCESS_LIFETIME = timedelta(minutes=15)


@dataclass(frozen=True)
class AccessClaims:
    user_id: UUID
    session_id: UUID
    expires_at: datetime


@dataclass(frozen=True)
class IssuedAccess:
    token: SecretStr
    expires_at: datetime


class AccessTokens:
    def __init__(self, signing_key: SecretStr) -> None:
        # Caller supplies a separately generated, high-entropy secret. No default.
        if len(signing_key.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("Access signing key must be at least 32 bytes")
        self._key = signing_key

    def issue(self, credentials: SessionCredentials) -> IssuedAccess:
        now = datetime.now(UTC).replace(microsecond=0)
        expires = min(now + _ACCESS_LIFETIME, credentials.family_expires_at.replace(microsecond=0))
        if expires <= now:
            raise ValueError("Session deadline expired")
        claims = {
            "iss": _ISSUER,
            "aud": _AUDIENCE,
            "sub": str(credentials.user_id),
            "sid": str(credentials.session_id),
            "token_use": "access",
            "iat": int(now.timestamp()),
            "nbf": int(now.timestamp()),
            "exp": int(expires.timestamp()),
        }
        token = jwt.encode(claims, self._key.get_secret_value(), algorithm="HS256")
        return IssuedAccess(SecretStr(token), expires)

    def verify(self, token: SecretStr) -> AccessClaims | None:
        raw = token.get_secret_value()
        if not raw or len(raw) > 4096:
            return None
        try:
            claims = jwt.decode(
                raw,
                self._key.get_secret_value(),
                algorithms=["HS256"],
                issuer=_ISSUER,
                audience=_AUDIENCE,
                options={"require": ["iss", "aud", "sub", "sid", "token_use", "iat", "nbf", "exp"]},
            )
            if claims["token_use"] != "access" or claims["aud"] != _AUDIENCE:
                return None
            if any(type(claims[key]) is not int for key in ("iat", "nbf", "exp")):
                return None
            if not 0 < claims["exp"] - claims["iat"] <= 900 or claims["nbf"] != claims["iat"]:
                return None
            if not isinstance(claims["sub"], str) or not isinstance(claims["sid"], str):
                return None
            user_id, session_id = UUID(claims["sub"]), UUID(claims["sid"])
            if user_id.version != 7 or session_id.version != 7:
                return None
            if claims["sub"] != str(user_id) or claims["sid"] != str(session_id):
                return None
            return AccessClaims(user_id, session_id, datetime.fromtimestamp(claims["exp"], UTC))
        except jwt.InvalidTokenError, ValueError, TypeError, OverflowError, OSError:
            return None


def write_session_cookies(
    response: Response, credentials: SessionCredentials, access: IssuedAccess
) -> None:
    """Call only after the caller's session transaction successfully commits."""
    now = datetime.now(UTC)
    access_seconds = int((access.expires_at - now).total_seconds())
    refresh_seconds = int((credentials.family_expires_at - now).total_seconds())
    if not 0 < access_seconds <= refresh_seconds:
        raise ValueError("Invalid session deadline")
    response.headers["Cache-Control"] = "no-store"
    for name, value, path, http_only, ttl in (
        ("axora_access", access.token, "/api/v1", True, access_seconds),
        ("axora_refresh", credentials.refresh, "/api/v1/auth/refresh", True, refresh_seconds),
        ("axora_csrf", credentials.csrf, "/", False, refresh_seconds),
    ):
        response.set_cookie(
            name,
            value.get_secret_value(),
            max_age=ttl,
            path=path,
            secure=True,
            httponly=http_only,
            samesite="lax",
        )


def clear_session_cookies(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    for name, path, http_only in (
        ("axora_access", "/api/v1", True),
        ("axora_refresh", "/api/v1/auth/refresh", True),
        ("axora_csrf", "/", False),
    ):
        response.delete_cookie(name, path=path, secure=True, httponly=http_only, samesite="lax")
