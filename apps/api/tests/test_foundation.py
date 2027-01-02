import hashlib
import json
from pathlib import Path
from uuid import uuid7

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from pydantic import SecretStr, ValidationError

from axora_api.config import Settings
from axora_api.identity.auth_boundary import Principal, require_principal
from axora_api.main import create_app

ROOT = Path(__file__).resolve().parents[3]
API = ROOT / "apps" / "api"
BASELINE = ROOT / "contracts/baselines/v1.0.0"
CONTRACT = yaml.safe_load((BASELINE / "openapi.bundle.yaml").read_text())


def validate_schema(name: str, body: object) -> None:
    Draft202012Validator(
        {"$ref": f"#/components/schemas/{name}", "components": CONTRACT["components"]}
    ).validate(body)


def test_snapshot_and_contract_frozen():
    migration = API / "migrations/sql/0001_phase2_baseline.sql"
    assert migration.read_bytes() == (ROOT / "docs/database/schema.sql").read_bytes()
    assert hashlib.sha256(migration.read_bytes()).hexdigest() == (
        "1031693b863ee0d14447c74b3cf08d3acd4565115ec85ddd3093597436174029"
    )
    learning = API / "migrations/sql/0002_d101_learning.sql"
    assert learning.read_bytes() == (ROOT / "docs/database/learning-v1.1.0.sql").read_bytes()
    assert hashlib.sha256(learning.read_bytes()).hexdigest() == (
        "23e1012da57aebdc4d9280b1099511066b83074e4dcfa9675004ad8d3b6418e9"
    )
    manifest = json.loads((BASELINE / "manifest.json").read_text())
    assert (
        hashlib.sha256((BASELINE / "openapi.bundle.yaml").read_bytes()).hexdigest()
        == (manifest["files"]["openapi.bundle.yaml"]["sha256"])
    )


def test_database_configuration_no_sqlite():
    with pytest.raises(ValidationError):
        Settings(database_url=SecretStr("sqlite:///:memory:"))


def test_contract_paths_auth_boundary_and_operational_probes():
    # Unreachable address chosen deliberately. Auth-gate tests never access a real DB.
    settings = Settings(
        database_url=SecretStr("postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
    )
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/readyz").status_code == 503
        assert client.get("/openapi.json").status_code == 404
        for path in [
            "/api/v1/organizations",
            f"/api/v1/organizations/{uuid7()}",
            f"/api/v1/organizations/{uuid7()}/projects",
            f"/api/v1/organizations/{uuid7()}/projects/{uuid7()}",
            f"/api/v1/organizations/{uuid7()}/media",
            f"/api/v1/organizations/{uuid7()}/media/{uuid7()}",
            f"/api/v1/organizations/{uuid7()}/storage",
            f"/api/v1/organizations/{uuid7()}/credits/balance",
            f"/api/v1/organizations/{uuid7()}/credits/allocations",
            f"/api/v1/organizations/{uuid7()}/credits/history",
            f"/api/v1/organizations/{uuid7()}/plans",
            f"/api/v1/organizations/{uuid7()}/credit-packs",
            f"/api/v1/organizations/{uuid7()}/subscriptions/current",
            f"/api/v1/organizations/{uuid7()}/models",
            f"/api/v1/organizations/{uuid7()}/models/{uuid7()}",
            f"/api/v1/organizations/{uuid7()}/generations",
            f"/api/v1/organizations/{uuid7()}/generations/{uuid7()}",
            f"/api/v1/organizations/{uuid7()}/presets",
            f"/api/v1/organizations/{uuid7()}/favorites",
            f"/api/v1/organizations/{uuid7()}/library",
            f"/api/v1/organizations/{uuid7()}/projects/{uuid7()}/assets",
        ]:
            response = client.get(path)
            assert response.status_code == 401
            validate_schema("Error", response.json())
            assert response.json()["code"] == "AUTH_REQUIRED"
            # No user ID, token or arbitrary client header accepted before Phase 6.
            response = client.get(
                path, headers={"x-user-id": str(uuid7()), "cookie": "axora_access=forged"}
            )
            assert response.status_code == 401
            validate_schema("Error", response.json())
        path = f"/api/v1/organizations/{uuid7()}/projects"
        response = client.post(
            path,
            json={"name": "Test"},
            headers={
                "X-CSRF-Token": "forged",
                "Idempotency-Key": "test-key-123",
            },
        )
        assert response.status_code == 401
        validate_schema("Error", response.json())
        app.dependency_overrides[require_principal] = lambda: Principal(uuid7())
        # Authenticating alone must not authorize mutation before the CSRF seam is implemented.
        response = client.post(
            path,
            json={"name": "Test"},
            headers={
                "X-CSRF-Token": "forged",
                "Idempotency-Key": "test-key-123",
            },
        )
        assert response.status_code == 403
    implemented = app.openapi()["paths"]
    assert set(implemented) == {
        "/api/v1/auth/password/forgot",
        "/api/v1/auth/password/reset",
        "/api/v1/auth/mfa/setup",
        "/api/v1/auth/mfa/verify",
        "/api/v1/admin/users",
        "/api/v1/admin/users/{user_id}/roles",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/sessions",
        "/api/v1/auth/sessions/{session_id}",
        "/api/v1/auth/registration-requests",
        "/api/v1/auth/verify-email",
        "/api/v1/auth/resend-verification",
        "/api/v1/organizations",
        "/api/v1/organizations/{org_id}",
        "/api/v1/organizations/{org_id}/projects",
        "/api/v1/organizations/{org_id}/projects/{project_id}",
        "/api/v1/organizations/{org_id}/media",
        "/api/v1/organizations/{org_id}/media/{asset_id}",
        "/api/v1/organizations/{org_id}/storage",
        "/api/v1/organizations/{org_id}/credits/balance",
        "/api/v1/organizations/{org_id}/credits/allocations",
        "/api/v1/organizations/{org_id}/credits/history",
        "/api/v1/organizations/{org_id}/plans",
        "/api/v1/organizations/{org_id}/credit-packs",
        "/api/v1/organizations/{org_id}/subscriptions/current",
        "/api/v1/organizations/{org_id}/models",
        "/api/v1/organizations/{org_id}/models/{model_version_id}",
        "/api/v1/organizations/{org_id}/generations",
        "/api/v1/organizations/{org_id}/generations/{job_id}",
        "/api/v1/organizations/{org_id}/presets",
        "/api/v1/organizations/{org_id}/presets/{preset_id}",
        "/api/v1/organizations/{org_id}/favorites",
        "/api/v1/organizations/{org_id}/favorites/{asset_id}",
        "/api/v1/organizations/{org_id}/library",
        "/api/v1/organizations/{org_id}/library/{asset_id}",
        "/api/v1/organizations/{org_id}/projects/{project_id}/assets",
        "/api/v1/organizations/{org_id}/projects/{project_id}/assets/{asset_id}",
    }
    for path, operations in implemented.items():
        for method, operation in operations.items():
            baseline = (
                yaml.safe_load(
                    (ROOT / "contracts/extensions/v1.3.0/registration.yaml").read_text()
                )["paths"][path][method]
                if path == "/api/v1/auth/registration-requests"
                else CONTRACT["paths"][path][method]
            )
            assert operation["operationId"] == baseline["operationId"]
            assert operation.get("security", []) == baseline["security"]


def test_registration_default_disabled_and_legacy_inactive():
    app = create_app(
        Settings(database_url=SecretStr("postgresql+psycopg://unused:unused@127.0.0.1:1/unused"))
    )
    with TestClient(app) as client:
        requests = {
            "registration-requests": {
                "email": "test@example.com",
                "password": "test-only-password",
                "terms_version": "test",
            },
            "resend-verification": {"email": "test@example.com"},
            "verify-email": {"token": "not-a-challenge"},
        }
        for route, body in requests.items():
            response = client.post("/api/v1/auth/" + route, json=body)
            assert response.status_code == 503
            validate_schema("Error", response.json())
            assert "set-cookie" not in response.headers
        assert (
            client.post("/api/v1/auth/register", json=requests["registration-requests"]).status_code
            == 404
        )


def test_session_http_default_fail_closed():
    app = create_app(
        Settings(database_url=SecretStr("postgresql+psycopg://unused:unused@127.0.0.1:1/unused"))
    )
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": "invalid"},
        )
        assert login.status_code == 503 and "set-cookie" not in login.headers
        assert client.get("/api/v1/auth/sessions").status_code in (401, 503)
        assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "fake"}).status_code in (
            401,
            503,
        )
        assert (
            client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": "fake"}).status_code == 503
        )


def test_rbac_matrix_matches_approved_baseline():
    from axora_api.identity.permission_catalog import PERMISSIONS

    matrix = yaml.safe_load((BASELINE / "access-matrix.yaml").read_text())["platform_permissions"]
    assert len(PERMISSIONS) == 52
    assert PERMISSIONS == {key: frozenset(value["roles"]) for key, value in matrix.items()}
    assert all(value["mfa_required"] for value in matrix.values())


def test_totp_rfc6238_vector():
    import base64

    from axora_api.identity.recovery_mfa import totp

    secret = SecretStr(base64.b32encode(b"12345678901234567890").decode())
    assert totp(secret, 1) == "287082"  # Six-digit truncation of RFC 6238 SHA1 example.
