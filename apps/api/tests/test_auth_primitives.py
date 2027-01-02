import secrets
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from uuid import uuid7

import jwt
import pytest
from argon2 import PasswordHasher, Type
from pydantic import SecretStr
from starlette.responses import Response

from axora_api.identity.access_tokens import (
    AccessTokens,
    clear_session_cookies,
    write_session_cookies,
)
from axora_api.identity.credentials import normalize_email
from axora_api.identity.passwords import Passwords
from axora_api.identity.session_store import SessionCredentials


def test_argon2id_password_hash_and_rehash():
    passwords = Passwords()
    good = SecretStr("synthetic test password 123")
    first = passwords.hash_new(good).get_secret_value()
    second = passwords.hash_new(good).get_secret_value()
    assert first.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert first != second and good.get_secret_value() not in first
    assert passwords.verify(good, first)
    assert not passwords.verify(SecretStr("incorrect password"), first)
    assert not passwords.verify(good, None)
    assert not passwords.verify(good, "malformed hash")
    assert not passwords.verify(good, first.replace("m=65536", "m=999999999"))
    assert not passwords.verify(SecretStr("x" * 257), first)
    assert not passwords.needs_rehash(first)
    legacy = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1, type=Type.ID).hash(
        good.get_secret_value()
    )
    assert passwords.verify(good, legacy)
    assert passwords.needs_rehash(legacy)
    for value in ("", "short", "x" * 257):
        with pytest.raises(ValueError):
            passwords.hash_new(SecretStr(value))


def _credentials(deadline=None):
    return SessionCredentials(
        uuid7(),
        uuid7(),
        uuid7(),
        deadline or datetime.now(UTC) + timedelta(days=1),
        SecretStr(secrets.token_urlsafe(32)),
        SecretStr(secrets.token_urlsafe(32)),
    )


def test_access_jwt_validations():
    key = SecretStr(secrets.token_urlsafe(48))
    tokens = AccessTokens(key)
    credentials = _credentials()
    issued = tokens.issue(credentials)
    claims = tokens.verify(issued.token)
    assert claims is not None and claims.user_id == credentials.user_id
    assert claims.session_id == credentials.session_id and claims.expires_at == issued.expires_at
    assert timedelta(minutes=14) < issued.expires_at - datetime.now(UTC) <= timedelta(minutes=15)
    assert AccessTokens(SecretStr(secrets.token_urlsafe(32))).verify(issued.token) is None
    raw = jwt.decode(
        issued.token.get_secret_value(),
        key.get_secret_value(),
        algorithms=["HS256"],
        audience="axora-browser",
        issuer="axora",
    )
    for changes in (
        {"token_use": "refresh"},
        {"aud": "other"},
        {"iss": "other"},
        {"exp": raw["iat"] - 1},
        {"exp": raw["iat"] + 901},
        {"sid": "invalid"},
        {"nbf": raw["iat"] + 3600},
        {"iat": str(raw["iat"])},
    ):
        bad = jwt.encode({**raw, **changes}, key.get_secret_value(), algorithm="HS256")
        assert tokens.verify(SecretStr(bad)) is None
    missing = {k: v for k, v in raw.items() if k != "sid"}
    assert (
        tokens.verify(SecretStr(jwt.encode(missing, key.get_secret_value(), algorithm="HS256")))
        is None
    )
    assert (
        tokens.verify(SecretStr(jwt.encode(raw, key.get_secret_value(), algorithm="HS384"))) is None
    )
    assert tokens.verify(SecretStr("garbage")) is None
    with pytest.raises(ValueError):
        AccessTokens(SecretStr("too short"))
    with pytest.raises(ValueError):
        tokens.issue(_credentials(datetime.now(UTC) - timedelta(seconds=1)))
    near = _credentials(datetime.now(UTC) + timedelta(minutes=2))
    assert tokens.issue(near).expires_at <= near.family_expires_at


def test_cookie_flags_and_clear():
    credentials = _credentials()
    access = AccessTokens(SecretStr(secrets.token_urlsafe(32))).issue(credentials)
    response = Response()
    write_session_cookies(response, credentials, access)
    assert response.headers["cache-control"] == "no-store"
    raw = response.headers.getlist("set-cookie")
    assert len(raw) == 3
    cookies = SimpleCookie()
    for header in raw:
        cookies.load(header)
    for name, path, http_only in (
        ("axora_access", "/api/v1", True),
        ("axora_refresh", "/api/v1/auth/refresh", True),
        ("axora_csrf", "/", False),
    ):
        item = cookies[name]
        assert item["secure"] and bool(item["httponly"]) == http_only
        assert item["path"] == path and item["samesite"] == "lax" and not item["domain"]
        assert int(item["max-age"]) > 0
    cleared = Response()
    clear_session_cookies(cleared)
    assert len(cleared.headers.getlist("set-cookie")) == 3
    for header in cleared.headers.getlist("set-cookie"):
        assert "Max-Age=0" in header and "Secure" in header


def test_email_normalization():
    assert normalize_email("Example.User@EXAMPLE.COM") == "example.user@example.com"
    for email in ("invalid", "a@", " x@example.com", "a" * 255 + "@example.com"):
        with pytest.raises(ValueError):
            normalize_email(email)
