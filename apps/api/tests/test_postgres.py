"""Integration tests against a dedicated disposable PostgreSQL 17 database only."""

import os
import subprocess
from pathlib import Path
from uuid import uuid7

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from test_foundation import validate_schema

from axora_api.config import Settings
from axora_api.db import get_session
from axora_api.identity.auth_boundary import Principal, require_principal
from axora_api.main import create_app

pytestmark = pytest.mark.postgres
API = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def database():
    url = os.getenv("AXORA_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set AXORA_TEST_DATABASE_URL to a disposable PostgreSQL 17 database")
    # Prevent mistaken use of a normal application database, including on local runs.
    from sqlalchemy.engine import make_url

    assert make_url(url).database == "axora_test", "Integration DB must be named axora_test"
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        version = int(connection.exec_driver_sql("SHOW server_version_num").scalar_one())
        assert 170000 <= version < 180000
    env = {**os.environ, "AXORA_MIGRATION_DATABASE_URL": url}
    for _ in range(2):
        subprocess.run(
            [os.sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=API,
            env=env,
            check=True,
        )
    yield url, engine
    engine.dispose()


def test_baseline_migration_and_readiness(database):
    url, engine = database
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
            SELECT count(*) FROM information_schema.tables
            WHERE table_schema IN ('iam','commerce','catalog','assets','jobs','compute','ops')
              AND table_type = 'BASE TABLE'
        """)
        ).scalar_one()
        assert rows == 104
        assert (
            connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            == "0001_phase2"
        )
    with TestClient(create_app(Settings(database_url=SecretStr(url)))) as client:
        assert client.get("/readyz").json() == {"status": "ready"}


def test_real_organization_reads_and_tenant_isolation(database):
    url, engine = database
    user_a, user_b, org_a, org_b, business = (uuid7() for _ in range(5))
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            for user in (user_a, user_b):
                connection.execute(
                    text("""
                    INSERT INTO iam.users(id,email_normalized,status)
                    VALUES (:id,:email,'ACTIVE')
                """),
                    {"id": user, "email": f"{user}@example.invalid"},
                )
            for org, user, kind in (
                (org_a, user_a, "PERSONAL"),
                (org_b, user_b, "PERSONAL"),
                (business, user_a, "BUSINESS"),
            ):
                connection.execute(
                    text("""
                    INSERT INTO iam.organizations(id,owner_user_id,kind,name,status)
                    VALUES (:org,:user,:kind,'Synthetic test organization','ACTIVE')
                """),
                    {"org": org, "user": user, "kind": kind},
                )
                connection.execute(
                    text("""
                    INSERT INTO iam.organization_members(org_id,user_id,role)
                    VALUES (:org,:user,'OWNER')
                """),
                    {"org": org, "user": user},
                )

            app = create_app(Settings(database_url=SecretStr(url)))

            # Test-only dependency overrides: real DB reads, injected trusted principal.
            # No HTTP test header, token or production bypass is implemented.
            def test_session():
                with Session(bind=connection) as session:
                    yield session

            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user_a)
            with TestClient(app) as client:
                prefix = "/api/v1/organizations"
                response = client.get(prefix)
                assert response.status_code == 200
                validate_schema("OrganizationPage", response.json())
                assert [r["id"] for r in response.json()["items"]] == [str(org_a)]
                assert response.json()["next_cursor"] is None
                response = client.get(f"{prefix}/{org_a}")
                assert response.status_code == 200
                validate_schema("Organization", response.json())
                for forbidden in (org_b, business, uuid7()):
                    response = client.get(f"{prefix}/{forbidden}")
                    assert response.status_code == 404
                    validate_schema("Error", response.json())
                for query in ("?cursor=bad", "?limit=101"):
                    response = client.get(prefix + query)
                    assert response.status_code == 422
                    validate_schema("Error", response.json())
                response = client.get(prefix + "?limit=1&cursor=" + str(org_a))
                assert response.json() == {"items": [], "next_cursor": None}
                connection.execute(
                    text("UPDATE iam.organization_members SET active=false WHERE org_id=:org"),
                    {"org": org_a},
                )
                assert client.get(f"{prefix}/{org_a}").status_code == 404
                assert client.get(prefix).json()["items"] == []
        finally:
            tx.rollback()
