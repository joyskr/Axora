"""Integration tests against a dedicated disposable PostgreSQL 17 database only."""

import json
import os
import secrets
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid7

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from test_foundation import validate_schema

from axora_api.config import Settings
from axora_api.db import get_session
from axora_api.identity.access_tokens import AccessTokens
from axora_api.identity.auth_boundary import Principal, require_principal
from axora_api.identity.credentials import (
    authenticate_access,
    authenticate_ordinary_password,
    register_pending_verification,
)
from axora_api.identity.passwords import Passwords
from axora_api.identity.provisioning import (
    FreePlanUnavailable,
    ProvisionedWorkspace,
    ProvisioningConflict,
    provision_personal_workspace,
)
from axora_api.identity.session_store import (
    consume_email_verification,
    is_active_ordinary_session,
    issue_email_verification,
    revoke_own_family,
    rotate_ordinary_session,
    start_verified_ordinary_session,
)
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
    # Exercise the exact baseline first on a fresh disposable DB, then forward migrate.
    with engine.connect() as conn:
        fresh = (
            conn.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one() is None
        )
    if fresh:
        subprocess.run(
            [os.sys.executable, "-m", "alembic", "upgrade", "0001_phase2"],
            cwd=API,
            env=env,
            check=True,
        )
        with engine.begin() as conn:
            assert conn.execute(text("SELECT to_regnamespace('learning')")).scalar_one() is None
            conn.execute(
                text(
                    "INSERT INTO iam.users(id,email_normalized,status) "
                    "VALUES (:id,'migration-preservation@example.invalid','ACTIVE')"
                ),
                {"id": uuid7()},
            )
    for _ in range(2):
        subprocess.run(
            [os.sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=API,
            env=env,
            check=True,
        )
    for _ in range(2):
        for script in (
            "workspace_runtime_grants.sql",
            "media_read_runtime_grants.sql",
            "api_runtime_grants.sql",
            "registration_runtime_grants.sql",
            "session_runtime_grants.sql",
            "rbac_runtime_grants.sql",
        ):
            sql = (API / "deployment" / script).read_text()
            body = sql.split("\nBEGIN;\n", 1)[1].rsplit("\nCOMMIT;", 1)[0]
            with engine.begin() as conn:
                with conn.connection.driver_connection.cursor() as cursor:
                    cursor.execute(body, prepare=False)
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
        assert rows == 108
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM information_schema.tables "
                    "WHERE table_schema='learning' AND table_type='BASE TABLE'"
                )
            ).scalar_one()
            == 5
        )
        assert (
            connection.execute(text("SELECT count(*) FROM learning.consent_grants")).scalar_one()
            == 0
        )
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM iam.users "
                    "WHERE email_normalized='migration-preservation@example.invalid'"
                )
            ).scalar_one()
            == 1
        )
        assert (
            connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            == "0004_d105_referrals"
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


def _published_free_plan(connection, *, quota=12345):
    plan, version = uuid7(), uuid7()
    entitlements = {
        "model_version_ids": [],
        "generator_types": [],
        "max_concurrent_jobs": 1,
        "max_paid_outputs": 1,
        "storage_quota_bytes": quota,
        "media_retention_seconds": 86400,
        "queue_weight": 1,
        "max_resolution_pixels": 1,
        "max_video_duration_ms": 1,
    }
    validate_schema("Entitlements", entitlements)
    connection.execute(
        text(
            "INSERT INTO commerce.subscription_plans(id,code,name) VALUES (:p,'FREE','CI fixture')"
        ),
        {"p": plan},
    )
    connection.execute(
        text("""
            INSERT INTO commerce.plan_versions
              (id,plan_id,version,display_name,entitlements,allocation_frequency,allocation_units,
               status)
            VALUES (:v,:p,1,'CI fixture',CAST(:entitlements AS jsonb),'MONTHLY',0,'DRAFT')
        """),
        {"p": plan, "v": version, "entitlements": json.dumps(entitlements)},
    )
    connection.execute(
        text("""UPDATE commerce.plan_versions SET status='PUBLISHED',
             effective_at=CURRENT_TIMESTAMP,published_at=CURRENT_TIMESTAMP WHERE id=:v"""),
        {"v": version},
    )
    return version


def _provision(connection, email):
    return provision_personal_workspace(
        connection,
        email=email,
        password_hash=SecretStr("synthetic-prehashed-test-value"),
        display_name=None,
        terms_version="test-only",
        region="IN",
        currency="INR",
        request_id=uuid7(),
    )


def test_provisioning_requires_effective_free_plan(database):
    _, engine = database
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            with pytest.raises(FreePlanUnavailable):
                _provision(connection, "missing-free@example.invalid")
            assert (
                connection.execute(
                    text(
                        "SELECT count(*) FROM iam.users "
                        "WHERE email_normalized='missing-free@example.invalid'"
                    )
                ).scalar_one()
                == 0
            )
        finally:
            tx.rollback()


def test_provisioning_atomic_scope_and_default_consent(database):
    _, engine = database
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            version = _published_free_plan(connection)
            workspace = _provision(connection, "  Provisioning@Example.invalid ")
            assert workspace.free_plan_version_id == version
            for id_ in (
                workspace.user_id,
                workspace.org_id,
                workspace.wallet_id,
                workspace.billing_account_id,
            ):
                assert id_.version == 7
            params = {"org": workspace.org_id, "user": workspace.user_id}
            row = (
                connection.execute(
                    text("""
                    SELECT u.email_normalized,u.email_verified_at,o.kind,m.role,b.currency,
                        w.id AS wallet_id,s.quota_bytes,s.used_bytes,s.reserved_bytes,
                        pref.consent_version,pref.consent_at
                    FROM iam.users u JOIN iam.organizations o ON o.owner_user_id=u.id
                    JOIN iam.organization_members m ON m.org_id=o.id AND m.user_id=u.id
                    JOIN commerce.billing_accounts b ON b.org_id=o.id
                    JOIN commerce.credit_wallets w ON w.org_id=o.id
                    JOIN assets.storage_usage s ON s.org_id=o.id
                    JOIN iam.user_preferences pref ON pref.user_id=u.id
                    WHERE u.id=:user AND o.id=:org
                """),
                    params,
                )
                .mappings()
                .one()
            )
            assert row["email_normalized"] == "provisioning@example.invalid"
            assert row["kind"] == "PERSONAL" and row["role"] == "OWNER"
            assert row["currency"] == "INR" and row["wallet_id"] == workspace.wallet_id
            assert (row["quota_bytes"], row["used_bytes"], row["reserved_bytes"]) == (12345, 0, 0)
            assert row["email_verified_at"] is None
            assert row["consent_version"] is None and row["consent_at"] is None
            for table in (
                "commerce.credit_allocations",
                "commerce.subscriptions",
                "learning.consent_grants",
            ):
                assert (
                    connection.execute(
                        text(f"SELECT count(*) FROM {table} WHERE org_id=:org"), params
                    ).scalar_one()
                    == 0
                )
            assert connection.execute(
                text(
                    "SELECT metadata->>'free_plan_version_id' FROM ops.audit_logs WHERE org_id=:org"
                ),
                params,
            ).scalar_one() == str(version)
            with pytest.raises(ProvisioningConflict):
                _provision(connection, "PROVISIONING@example.invalid")
            assert (
                connection.execute(
                    text("SELECT count(*) FROM iam.organizations WHERE owner_user_id=:user"), params
                ).scalar_one()
                == 1
            )
            # A failure at the final audit write must roll back ALL earlier inserts,
            # including when the caller catches the error inside the outer transaction.
            connection.execute(
                text("""ALTER TABLE ops.audit_logs
                    ADD CONSTRAINT ci_reject_provision
                    CHECK (action <> 'ACCOUNT_PROVISIONED') NOT VALID""")
            )
            counts = {
                table: connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
                for table in (
                    "iam.users",
                    "iam.organizations",
                    "iam.organization_members",
                    "commerce.billing_accounts",
                    "commerce.credit_wallets",
                    "assets.storage_usage",
                    "iam.user_preferences",
                )
            }
            with pytest.raises(SQLAlchemyError):
                _provision(connection, "late-failure@example.invalid")
            for table, previous in counts.items():
                assert (
                    connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
                    == previous
                )
        finally:
            tx.rollback()


def test_concurrent_duplicate_identity(database):
    _, engine = database
    # Disposable CI DB only; commit catalog fixture and run two real transactions.
    with engine.begin() as connection:
        _published_free_plan(connection)
    barrier = Barrier(2)

    def submit():
        with engine.begin() as connection:
            barrier.wait(timeout=10)
            try:
                return _provision(connection, "concurrent-provision@example.invalid")
            except ProvisioningConflict:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]
    assert sum(isinstance(result, ProvisionedWorkspace) for result in results) == 1
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("""
            SELECT count(*) FROM iam.users u
            JOIN iam.organizations o ON o.owner_user_id=u.id
            JOIN commerce.credit_wallets w ON w.org_id=o.id
            WHERE u.email_normalized='concurrent-provision@example.invalid'
        """)
            ).scalar_one()
            == 1
        )


def _install_workspace_role(engine):
    sql = (API / "deployment/workspace_runtime_grants.sql").read_text()
    body = sql.split("\nBEGIN;\n", 1)[1].rsplit("\nCOMMIT;", 1)[0]
    with engine.begin() as connection:
        for _ in range(2):
            with connection.connection.driver_connection.cursor() as cursor:
                cursor.execute(body, prepare=False)


def _insert_project_owner(connection):
    user, org = uuid7(), uuid7()
    connection.execute(
        text("INSERT INTO iam.users(id,email_normalized,status) VALUES (:id,:email,'ACTIVE')"),
        {"id": user, "email": f"{user}@example.invalid"},
    )
    connection.execute(
        text("""
        INSERT INTO iam.organizations(id,owner_user_id,kind,name,status)
        VALUES (:org,:user,'PERSONAL','Fixture','ACTIVE')
        """),
        {"org": org, "user": user},
    )
    connection.execute(
        text(
            "INSERT INTO iam.organization_members(org_id,user_id,role) VALUES (:org,:user,'OWNER')"
        ),
        {"org": org, "user": user},
    )
    return user, org


def test_workspace_role_and_project_lifecycle(database):
    from axora_api.identity.auth_boundary import require_mutation_principal

    url, engine = database
    _install_workspace_role(engine)
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            user, org = _insert_project_owner(connection)
            other, other_org = _insert_project_owner(connection)
            other_project, asset = uuid7(), uuid7()
            connection.execute(
                text("""INSERT INTO assets.projects(id,org_id,name,created_by)
                    VALUES (:id,:org,'Other tenant',:user)"""),
                {"id": other_project, "org": other_org, "user": other},
            )
            connection.execute(
                text("""INSERT INTO assets.media_assets(id,org_id,kind,origin,status)
                    VALUES (:id,:org,'IMAGE','UPLOAD','ACTIVE')"""),
                {"id": asset, "org": org},
            )
            connection.execute(text("SET LOCAL ROLE axora_workspace_runtime"))
            for table, privilege in (
                ("iam.users", "INSERT"),
                ("assets.projects", "DELETE"),
                ("assets.media_assets", "DELETE"),
                ("commerce.credit_ledger_entries", "INSERT"),
                ("learning.consent_grants", "SELECT"),
                ("ops.audit_logs", "SELECT"),
            ):
                assert not connection.execute(
                    text("""SELECT has_table_privilege(current_user,c.oid,:privilege)
                        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                        WHERE n.nspname || '.' || c.relname=:table"""),
                    {"table": table, "privilege": privilege},
                ).scalar_one()
            assert not connection.execute(
                text("""
                SELECT has_column_privilege(current_user,'iam.users','password_hash','SELECT')
                """)
            ).scalar_one()
            assert connection.execute(
                text("""
                SELECT has_column_privilege(current_user,'assets.projects','name','UPDATE')
                """)
            ).scalar_one()
            # Confirm actual SQL denial, not just introspection.
            with pytest.raises(SQLAlchemyError), connection.begin_nested():
                connection.execute(text("SELECT password_hash FROM iam.users"))
            app = create_app(Settings(database_url=SecretStr(url)))

            def test_session():
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            app.dependency_overrides[require_mutation_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}/projects"
            headers = {"X-CSRF-Token": "synthetic", "Idempotency-Key": "project-create-001"}
            with TestClient(app) as client:
                reply = client.post(prefix, json={"name": "Campaign"}, headers=headers)
                assert reply.status_code == 201, reply.text
                first = reply.json()
                validate_schema("Project", first)
                assert (
                    client.post(prefix, json={"name": "Campaign"}, headers=headers).json() == first
                )
                conflict = client.post(prefix, json={"name": "Different"}, headers=headers)
                assert conflict.status_code == 409
                assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
                project_id = first["id"]
                second = client.post(
                    prefix,
                    json={"name": "Second"},
                    headers={**headers, "Idempotency-Key": "project-create-002"},
                ).json()
                page = client.get(prefix + "?limit=1").json()
                validate_schema("ProjectPage", page)
                assert len(page["items"]) == 1 and page["next_cursor"]
                next_page = client.get(prefix + "?limit=1&cursor=" + page["next_cursor"]).json()
                assert next_page["items"] == [second] and next_page["next_cursor"] is None
                assert client.get(prefix + "?cursor=bad").status_code == 422
                assert client.get(prefix + "/" + str(other_project)).status_code == 404
                assert client.get(f"/api/v1/organizations/{other_org}/projects").status_code == 404
                assert (
                    client.post(
                        f"/api/v1/organizations/{other_org}/projects",
                        json={"name": "Unauthorized"},
                        headers=headers,
                    ).status_code
                    == 404
                )
                path = prefix + "/" + project_id
                assert client.get(path).json() == first
                changed = client.patch(path, json={"name": "Renamed"}, headers=headers)
                assert changed.status_code == 200 and changed.json()["name"] == "Renamed"
                # Project delete removes links without deleting media or touching quota.
                connection.execute(text("RESET ROLE"))
                connection.execute(
                    text("""INSERT INTO assets.project_assets(org_id,project_id,asset_id)
                        VALUES (:org,:project,:asset)"""),
                    {"org": org, "project": project_id, "asset": asset},
                )
                connection.execute(text("SET LOCAL ROLE axora_workspace_runtime"))
                assert client.delete(path, headers=headers).status_code == 204
                assert client.get(path).status_code == 404
                assert (
                    client.post(prefix, json={"name": "Campaign"}, headers=headers).status_code
                    == 404
                )
                assert client.get(prefix).json()["items"] == [second]
                connection.execute(text("RESET ROLE"))
                assert (
                    connection.execute(
                        text("""
                    SELECT count(*) FROM assets.project_assets WHERE project_id=:id
                    """),
                        {"id": project_id},
                    ).scalar_one()
                    == 0
                )
                assert (
                    connection.execute(
                        text("""
                    SELECT status FROM assets.media_assets WHERE id=:asset
                    """),
                        {"asset": asset},
                    ).scalar_one()
                    == "ACTIVE"
                )
                assert (
                    connection.execute(
                        text("""
                    SELECT count(*) FROM ops.audit_logs WHERE org_id=:org AND target_type='PROJECT'
                    """),
                        {"org": org},
                    ).scalar_one()
                    == 4
                )
                connection.execute(
                    text("UPDATE iam.organization_members SET active=false WHERE org_id=:org"),
                    {"org": org},
                )
                connection.execute(text("SET LOCAL ROLE axora_workspace_runtime"))
                assert client.get(prefix).status_code == 404
                assert (
                    client.post(
                        prefix,
                        json={"name": "Second"},
                        headers={**headers, "Idempotency-Key": "project-create-002"},
                    ).status_code
                    == 404
                )
        finally:
            tx.rollback()


def test_concurrent_project_idempotency(database):
    from axora_api.projects.routes import ProjectWrite, create_project

    _, engine = database
    _install_workspace_role(engine)
    with engine.begin() as connection:
        user, org = _insert_project_owner(connection)
    barrier = Barrier(2)

    def submit():
        with Session(engine) as session, session.begin():
            session.execute(text("SET LOCAL ROLE axora_workspace_runtime"))
            barrier.wait(timeout=10)
            return create_project(
                session, user, org, ProjectWrite(name="Concurrent"), "same-key-123"
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]
    assert results[0] == results[1]
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM assets.projects WHERE org_id=:org"), {"org": org}
            ).scalar_one()
            == 1
        )
        assert (
            connection.execute(
                text("""
            SELECT count(*) FROM ops.audit_logs WHERE org_id=:org AND action='PROJECT_CREATED'
            """),
                {"org": org},
            ).scalar_one()
            == 1
        )


def test_private_media_lifecycle_and_read_role(database, tmp_path):
    from hashlib import sha256

    from axora_api.errors import ApiError
    from axora_api.media.lifecycle import (
        UploadPolicy,
        complete_upload,
        expire_abandoned_upload,
        ingest_upload,
        reserve_upload,
    )
    from axora_api.media.storage import LocalPrivateStorage, ObjectRef, StorageFailure

    url, engine = database
    sql = (API / "deployment/media_read_runtime_grants.sql").read_text()
    body = sql.split("\nBEGIN;\n", 1)[1].rsplit("\nCOMMIT;", 1)[0]
    with engine.begin() as connection:
        for _ in range(2):
            with connection.connection.driver_connection.cursor() as cursor:
                cursor.execute(body, prepare=False)
    storage = LocalPrivateStorage(tmp_path / "private")
    policy = UploadPolicy({"image/png": "IMAGE"}, 10, 3600)
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            user, org = _insert_project_owner(connection)
            _, other_org = _insert_project_owner(connection)
            connection.execute(
                text("INSERT INTO assets.storage_usage VALUES (:org,0,0,10,0)"), {"org": org}
            )

            def test_session():
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            def reserve(size):
                with (
                    Session(bind=connection, join_transaction_mode="create_savepoint") as s,
                    s.begin(),
                ):
                    return reserve_upload(s, user, org, "IMAGE", "image/png", size, None, policy)

            first = reserve(6)
            with pytest.raises(ApiError, match="Insufficient storage quota"):
                reserve(5)
            with Session(bind=connection, join_transaction_mode="create_savepoint") as s, s.begin():
                ingest_upload(s, storage, user, org, first.upload_id, [b"abc", b"def"])
            with pytest.raises(ApiError, match="Object verification failed"):
                with (
                    Session(bind=connection, join_transaction_mode="create_savepoint") as s,
                    s.begin(),
                ):
                    complete_upload(s, storage, user, org, first.upload_id, "0" * 64)
            for _ in range(2):
                with (
                    Session(bind=connection, join_transaction_mode="create_savepoint") as s,
                    s.begin(),
                ):
                    assert (
                        complete_upload(
                            s, storage, user, org, first.upload_id, sha256(b"abcdef").hexdigest()
                        )
                        == first.asset_id
                    )
            second = reserve(4)
            with Session(bind=connection, join_transaction_mode="create_savepoint") as s, s.begin():
                ingest_upload(s, storage, user, org, second.upload_id, [b"test"])
                assert not expire_abandoned_upload(s, storage, org, second.upload_id)
            connection.execute(
                text(
                    "UPDATE assets.upload_sessions SET expires_at=now()-interval '1 second' "
                    "WHERE id=:id"
                ),
                {"id": second.upload_id},
            )
            hold = uuid7()
            connection.execute(
                text("""INSERT INTO ops.retention_holds
                    (id,org_id,target_type,target_id,reason,authorized_by)
                    VALUES (:id,:org,'MEDIA',:asset,'test',:user)"""),
                {"id": hold, "org": org, "asset": second.asset_id, "user": user},
            )
            with Session(bind=connection, join_transaction_mode="create_savepoint") as s, s.begin():
                assert not expire_abandoned_upload(s, storage, org, second.upload_id)
            connection.execute(
                text("UPDATE ops.retention_holds SET released_at=now() WHERE id=:id"), {"id": hold}
            )
            with Session(bind=connection, join_transaction_mode="create_savepoint") as s, s.begin():
                assert expire_abandoned_upload(s, storage, org, second.upload_id)
                assert not expire_abandoned_upload(s, storage, org, second.upload_id)
            with pytest.raises(StorageFailure):
                storage.inspect(ObjectRef(org, second.asset_id), 4)
            connection.execute(text("SET LOCAL ROLE axora_media_read_runtime"))
            assert not connection.execute(
                text("""
                SELECT has_column_privilege(
                    current_user,'assets.media_objects','object_key','SELECT')
            """)
            ).scalar_one()
            assert not connection.execute(
                text("""
                SELECT has_table_privilege(current_user,'assets.storage_usage','UPDATE')
            """)
            ).scalar_one()
            app = create_app(Settings(database_url=SecretStr(url)))
            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}"
            with TestClient(app) as client:
                reply = client.get(prefix + "/media")
                assert reply.status_code == 200, reply.text
                validate_schema("MediaPage", reply.json())
                assert [r["id"] for r in reply.json()["items"]] == [str(first.asset_id)]
                reply = client.get(prefix + f"/media/{first.asset_id}")
                assert reply.status_code == 200, reply.text
                validate_schema("Media", reply.json())
                assert reply.json()["status"] == "QUARANTINED"
                assert reply.json()["size_bytes"] == 6
                assert "object_key" not in reply.json()
                assert client.get(prefix + f"/media/{second.asset_id}").status_code == 404
                assert client.get(f"/api/v1/organizations/{other_org}/media").status_code == 404
                reply = client.get(prefix + "/storage")
                assert reply.status_code == 200, reply.text
                validate_schema("StorageUsage", reply.json())
                assert reply.json()["used_bytes"] == 6
                assert reply.json()["reserved_bytes"] == 0
        finally:
            tx.rollback()


def test_concurrent_upload_reservations(database):
    from axora_api.errors import ApiError
    from axora_api.media.lifecycle import UploadPolicy, reserve_upload

    _, engine = database
    policy = UploadPolicy({"image/png": "IMAGE"}, 10, 3600)
    with engine.begin() as connection:
        user, org = _insert_project_owner(connection)
        connection.execute(
            text("INSERT INTO assets.storage_usage VALUES (:org,0,0,10,0)"), {"org": org}
        )
    barrier = Barrier(2)

    def submit():
        try:
            with Session(engine) as session, session.begin():
                barrier.wait(timeout=10)
                reserve_upload(session, user, org, "IMAGE", "image/png", 6, None, policy)
            return True
        except ApiError as err:
            assert err.code == "STORAGE_QUOTA_EXCEEDED"
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        assert sorted(f.result(timeout=30) for f in futures) == [False, True]
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT reserved_bytes FROM assets.storage_usage WHERE org_id=:org"),
                {"org": org},
            ).scalar_one()
            == 6
        )
        assert (
            connection.execute(
                text("SELECT count(*) FROM assets.upload_sessions WHERE org_id=:org"), {"org": org}
            ).scalar_one()
            == 1
        )


def test_workspace_associations_and_presets(database):
    from axora_api.identity.auth_boundary import require_mutation_principal

    url, engine = database
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            user, org = _insert_project_owner(connection)
            other, other_org = _insert_project_owner(connection)
            project, other_project = uuid7(), uuid7()
            for p, o, u in [(project, org, user), (other_project, other_org, other)]:
                connection.execute(
                    text("""
                    INSERT INTO assets.projects(id,org_id,name,created_by)
                    VALUES (:p,:o,'Fixture',:u)
                """),
                    {"p": p, "o": o, "u": u},
                )
            asset, second, expired, quarantined, upload, foreign = [uuid7() for _ in range(6)]
            for a, o, origin, status, days in [
                (asset, org, "GENERATED", "ACTIVE", 1),
                (second, org, "GENERATED", "ACTIVE", 1),
                (expired, org, "GENERATED", "ACTIVE", -1),
                (quarantined, org, "UPLOAD", "QUARANTINED", 1),
                (upload, org, "UPLOAD", "ACTIVE", 1),
                (foreign, other_org, "GENERATED", "ACTIVE", 1),
            ]:
                connection.execute(
                    text("""
                    INSERT INTO assets.media_assets(id,org_id,kind,origin,status,expires_at)
                    VALUES (:a,:o,'IMAGE',:origin,:status,now()+:days*interval '1 day')
                """),
                    {"a": a, "o": o, "origin": origin, "status": status, "days": days},
                )
            connection.execute(
                text("""
                INSERT INTO assets.storage_usage
                (org_id,used_bytes,reserved_bytes,quota_bytes)
                VALUES (:org,20,0,100)
            """),
                {"org": org},
            )
            original_expiry = connection.execute(
                text("""
                SELECT expires_at FROM assets.media_assets WHERE id=:id
            """),
                {"id": asset},
            ).scalar_one()

            def test_session():
                connection.execute(text("SET LOCAL ROLE axora_api_runtime"))
                try:
                    with Session(
                        bind=connection, join_transaction_mode="create_savepoint"
                    ) as session:
                        yield session
                finally:
                    connection.execute(text("RESET ROLE"))

            app = create_app(Settings(database_url=SecretStr(url)))
            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            app.dependency_overrides[require_mutation_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}"
            headers = {"X-CSRF-Token": "fixture", "Idempotency-Key": "link-fixture-01"}
            project_path = f"{prefix}/projects/{project}/assets"
            with TestClient(app) as client:
                for bad in (foreign, expired, quarantined):
                    assert (
                        client.put(f"{prefix}/favorites/{bad}", headers=headers).status_code == 404
                    )
                    assert (
                        client.post(
                            project_path, json={"asset_id": str(bad)}, headers=headers
                        ).status_code
                        == 404
                    )
                assert client.put(f"{prefix}/library/{upload}", headers=headers).status_code == 409
                assert (
                    client.post(
                        f"{prefix}/projects/{other_project}/assets",
                        json={"asset_id": str(asset)},
                        headers=headers,
                    ).status_code
                    == 404
                )
                for _ in range(2):
                    for kind in ("favorites", "library"):
                        reply = client.put(f"{prefix}/{kind}/{asset}", headers=headers)
                        assert reply.status_code == 204, reply.text
                    reply = client.post(
                        project_path, json={"asset_id": str(asset)}, headers=headers
                    )
                    assert reply.status_code == 204, reply.text
                conflict = client.post(
                    project_path, json={"asset_id": str(second)}, headers=headers
                )
                assert conflict.status_code == 409, conflict.text
                assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
                for path in (f"{prefix}/favorites", f"{prefix}/library", project_path):
                    reply = client.get(path)
                    assert reply.status_code == 200, reply.text
                    validate_schema("MediaPage", reply.json())
                    assert [item["id"] for item in reply.json()["items"]] == [str(asset)]
                    assert reply.json()["items"][0]["saved"]
                    assert reply.json()["items"][0]["favorite"]
                connection.execute(
                    text("""
                    UPDATE assets.storage_usage SET quota_bytes=10 WHERE org_id=:org
                """),
                    {"org": org},
                )
                reply = client.put(f"{prefix}/library/{second}", headers=headers)
                assert reply.status_code == 409, reply.text
                assert reply.json()["code"] == "STORAGE_QUOTA_EXCEEDED"
                for kind in ("favorites", "library"):
                    assert (
                        client.delete(f"{prefix}/{kind}/{asset}", headers=headers).status_code
                        == 204
                    )
                assert client.delete(f"{project_path}/{asset}", headers=headers).status_code == 204
                # Replay must not recreate an explicitly removed link.
                assert (
                    client.post(
                        project_path, json={"asset_id": str(asset)}, headers=headers
                    ).status_code
                    == 204
                )
                assert client.get(project_path).json()["items"] == []
                assert client.get(f"{prefix}/library").json()["items"] == []
                assert client.get(f"{prefix}/favorites").json()["items"] == []
                # Presets store only owner metadata; arbitrary JSON is not executed.
                body = {"name": "Fixture", "settings": {"prompt": "sample", "nested": {"seed": 1}}}
                created = client.post(f"{prefix}/presets", json=body, headers=headers)
                assert created.status_code == 201, created.text
                validate_schema("Preset", created.json())
                preset_id = created.json()["id"]
                body["name"] = "Updated"
                reply = client.patch(f"{prefix}/presets/{preset_id}", json=body, headers=headers)
                assert reply.status_code == 200, reply.text
                assert reply.json()["name"] == "Updated"
                reply = client.get(f"{prefix}/presets")
                validate_schema("PresetPage", reply.json())
                assert len(reply.json()["items"]) == 1
                assert client.get(f"/api/v1/organizations/{other_org}/presets").status_code == 404
                assert (
                    client.delete(f"{prefix}/presets/{preset_id}", headers=headers).status_code
                    == 204
                )
                assert client.get(f"{prefix}/presets").json()["items"] == []
                assert (
                    connection.execute(
                        text("""
                    SELECT expires_at FROM assets.media_assets WHERE id=:id
                """),
                        {"id": asset},
                    ).scalar_one()
                    == original_expiry
                )
                assert (
                    connection.execute(
                        text("""
                    SELECT used_bytes FROM assets.storage_usage WHERE org_id=:org
                """),
                        {"org": org},
                    ).scalar_one()
                    == 20
                )
                connection.execute(
                    text("""
                    UPDATE iam.organization_members SET active=false WHERE org_id=:org
                """),
                    {"org": org},
                )
                assert client.get(f"{prefix}/favorites").status_code == 404
                assert (
                    client.post(f"{prefix}/presets", json=body, headers=headers).status_code == 404
                )
        finally:
            tx.rollback()


def test_catalog_and_generation_history(database):
    url, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            user, org = _insert_project_owner(conn)
            other, other_org = _insert_project_owner(conn)
            caps = [
                {
                    "generation_type": "TEXT_TO_IMAGE",
                    "parameter_schema": {"type": "object"},
                    "max_outputs": 4,
                    "independent_outputs": True,
                    "active_cancellation_supported": False,
                },
                {
                    "generation_type": "TEXT_TO_VIDEO",
                    "parameter_schema": {},
                    "max_outputs": 1,
                    "independent_outputs": False,
                    "active_cancellation_supported": False,
                },
            ]

            def model_fixture(code):
                model, version, workflow, license_id = [uuid7() for _ in range(4)]
                conn.execute(
                    text("""
                    INSERT INTO catalog.ai_models(id,code,name,enabled)
                    VALUES (:m,:code,'Fixture',true)
                """),
                    {"m": model, "code": code},
                )
                conn.execute(
                    text("""
                    INSERT INTO catalog.model_versions
                    (id,model_id,version,config_version,display_name,capabilities,parameter_schema,
                     enabled)
                    VALUES (:v,:m,'fixture',1,'Fixture',CAST(:caps AS jsonb),'{}',true)
                """),
                    {"v": version, "m": model, "caps": json.dumps(caps)},
                )
                conn.execute(
                    text("""
                    INSERT INTO catalog.model_workflows
                    (id,model_version_id,version,adapter,workflow_ref,sha256,enabled)
                    VALUES (:w,:v,1,'fixture','private-ref',:hash,true)
                """),
                    {"w": workflow, "v": version, "hash": "a" * 64},
                )
                conn.execute(
                    text("""
                    INSERT INTO catalog.model_resource_profiles
                    (id,model_version_id,workflow_id,min_vram_bytes,min_ram_bytes,constraints_json)
                    VALUES (:id,:v,:w,1,1,'{}')
                """),
                    {"id": uuid7(), "v": version, "w": workflow},
                )
                conn.execute(
                    text("""
                    INSERT INTO catalog.model_licenses
                    (id,model_version_id,source_uri,license_name,restrictions,approval_status,
                     verified_at,verified_by)
                    VALUES (:id,:v,'https://example.invalid/license','Fixture','{}',
                            'APPROVED',CURRENT_TIMESTAMP,:actor)
                """),
                    {"id": license_id, "v": version, "actor": user},
                )
                conn.execute(
                    text("""
                    UPDATE catalog.model_versions SET status='PUBLISHED',
                    published_at=CURRENT_TIMESTAMP,effective_at=CURRENT_TIMESTAMP
                    WHERE id=:v
                """),
                    {"v": version},
                )
                return model, version, workflow, license_id

            model, version, workflow, license_id = model_fixture("ci-valid")
            _, rejected, _, revoked = model_fixture("ci-revoked")
            conn.execute(
                text("""
                UPDATE catalog.model_licenses SET approval_status='REVOKED' WHERE id=:id
            """),
                {"id": revoked},
            )
            plan, plan_version, billing, subscription, wallet = [uuid7() for _ in range(5)]
            entitlements = {
                "model_version_ids": [str(version), str(rejected)],
                "generator_types": ["TEXT_TO_IMAGE"],
                "max_concurrent_jobs": 1,
                "max_paid_outputs": 2,
                "storage_quota_bytes": 1000,
                "media_retention_seconds": 86400,
                "queue_weight": 1,
                "max_resolution_pixels": 1000000,
                "max_video_duration_ms": 1000,
            }
            conn.execute(
                text("""
                INSERT INTO commerce.subscription_plans(id,code,name)
                VALUES (:id,'CI_PAID','Fixture')
            """),
                {"id": plan},
            )
            conn.execute(
                text("""
                INSERT INTO commerce.plan_versions(id,plan_id,version,display_name,entitlements,
                    allocation_frequency,allocation_units)
                VALUES (:id,:plan,1,'Fixture',CAST(:e AS jsonb),'MONTHLY',10)
            """),
                {"id": plan_version, "plan": plan, "e": json.dumps(entitlements)},
            )
            conn.execute(
                text("""
                INSERT INTO commerce.billing_accounts(id,org_id,region,currency)
                VALUES (:id,:org,'IN','INR')
            """),
                {"id": billing, "org": org},
            )
            conn.execute(
                text("""
                INSERT INTO commerce.subscriptions
                    (id,org_id,billing_account_id,status,billing_anchor)
                VALUES (:id,:org,:billing,'ACTIVE',CURRENT_TIMESTAMP)
            """),
                {"id": subscription, "org": org, "billing": billing},
            )
            conn.execute(
                text("""
                INSERT INTO commerce.subscription_periods
                (id,org_id,subscription_id,plan_version_id,starts_at,ends_at,billing_interval,
                 charge_minor,currency,entitlement_snapshot)
                VALUES (:id,:org,:sub,:plan,now()-interval '1 day',now()+interval '1 day',
                        'MONTHLY',100,'INR',CAST(:e AS jsonb))
            """),
                {
                    "id": uuid7(),
                    "org": org,
                    "sub": subscription,
                    "plan": plan_version,
                    "e": json.dumps(entitlements),
                },
            )
            conn.execute(
                text("INSERT INTO commerce.credit_wallets(id,org_id) VALUES (:id,:org)"),
                {"id": wallet, "org": org},
            )
            pricing, pricing_version = uuid7(), uuid7()
            conn.execute(
                text("""
                INSERT INTO catalog.pricing_rules(id,model_version_id,code)
                VALUES (:id,:v,'ci-pricing')
            """),
                {"id": pricing, "v": version},
            )
            conn.execute(
                text("""
                INSERT INTO catalog.pricing_rule_versions(id,rule_id,version,rules)
                VALUES (:id,:rule,1,'{}')
            """),
                {"id": pricing_version, "rule": pricing},
            )

            def job_fixture(owner, tenant, status):
                quote, job = uuid7(), uuid7()
                conn.execute(
                    text("""
                    INSERT INTO jobs.generation_quotes
                    (id,org_id,requester_id,model_version_id,workflow_id,pricing_version_id,
                     funding_class,generation_type,output_count,max_units,spec,entitlement_snapshot,
                     retention_snapshot,estimated_storage_bytes,expires_at,created_at)
                    VALUES (:q,:org,:user,:v,:w,:p,'PAID','TEXT_TO_IMAGE',1,10,
                            '{"prompt":"private fixture"}','{}','{}',1,now()+interval '5 min',now())
                """),
                    {
                        "q": quote,
                        "org": tenant,
                        "user": owner,
                        "v": version,
                        "w": workflow,
                        "p": pricing_version,
                    },
                )
                conn.execute(
                    text("""
                    INSERT INTO jobs.generation_jobs
                    (id,org_id,quote_id,requester_id,status,deadline,accepted_at,
                     terminal_at,settled_units)
                    VALUES (:id,:org,:q,:user,:status,now()+interval '1 hour',now(),
                    CASE WHEN :status='COMPLETED' THEN now() END,
                    CASE WHEN :status='COMPLETED' THEN 7 END)
                """),
                    {"id": job, "org": tenant, "q": quote, "user": owner, "status": status},
                )
                return job

            job = job_fixture(user, org, "IN_PROGRESS")
            done = job_fixture(user, org, "COMPLETED")
            foreign = job_fixture(other, other_org, "QUEUED")
            conn.execute(
                text("""
                INSERT INTO commerce.credit_reservations
                (id,org_id,job_id,wallet_id,status,reserved_units,created_at,deadline)
                VALUES (:id,:org,:job,:wallet,'ACTIVE',10,now(),now()+interval '1 hour')
            """),
                {"id": uuid7(), "org": org, "job": job, "wallet": wallet},
            )
            conn.execute(
                text("""
                INSERT INTO commerce.credit_reservations
                (id,org_id,job_id,wallet_id,status,reserved_units,created_at,deadline)
                VALUES (:id,:org,:job,:wallet,'SETTLED',10,now(),now()+interval '1 hour')
            """),
                {"id": uuid7(), "org": org, "job": done, "wallet": wallet},
            )
            attempt = uuid7()
            conn.execute(
                text("""
                INSERT INTO jobs.generation_attempts(id,org_id,job_id,attempt_no,status,stage)
                VALUES (:id,:org,:job,1,'RUNNING','INFERENCE')
            """),
                {"id": attempt, "org": org, "job": job},
            )
            conn.execute(
                text("""
                INSERT INTO jobs.job_progress_events(id,org_id,attempt_id,sequence,stage,
                                                     progress,occurred_at)
                VALUES (:id,:org,:a,1,'INFERENCE',42,now())
            """),
                {"id": uuid7(), "org": org, "a": attempt},
            )
            visible, quarantined = uuid7(), uuid7()
            for asset, status, job_id in [
                (visible, "ACTIVE", done),
                (quarantined, "QUARANTINED", job),
            ]:
                conn.execute(
                    text("""
                    INSERT INTO assets.media_assets(id,org_id,kind,origin,status,expires_at)
                    VALUES (:id,:org,'IMAGE','GENERATED',:status,now()+interval '1 day')
                """),
                    {"id": asset, "org": org, "status": status},
                )
                conn.execute(
                    text("""
                    INSERT INTO jobs.job_outputs(id,org_id,job_id,output_no,asset_id,status)
                    VALUES (:id,:org,:job,0,:asset,'SUCCEEDED')
                """),
                    {"id": uuid7(), "org": org, "job": job_id, "asset": asset},
                )

            def test_session():
                conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
                try:
                    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                        yield session
                finally:
                    conn.execute(text("RESET ROLE"))

            app = create_app(Settings(database_url=SecretStr(url)))
            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}"
            with TestClient(app) as client:
                reply = client.get(prefix + "/models")
                assert reply.status_code == 200, reply.text
                validate_schema("ModelPage", reply.json())
                assert len(reply.json()["items"]) == 1
                result = reply.json()["items"][0]
                assert result["id"] == str(model) and result["version_id"] == str(version)
                assert result["capabilities"][0]["max_outputs"] == 2
                assert len(result["capabilities"]) == 1 and not result["available"]
                assert client.get(prefix + f"/models/{rejected}").status_code == 404
                assert client.get(prefix + f"/models/{version}").status_code == 200
                conn.execute(
                    text("""
                    UPDATE catalog.model_licenses SET approval_status='REVOKED' WHERE id=:id
                """),
                    {"id": license_id},
                )
                assert client.get(prefix + "/models").json()["items"] == []
                reply = client.get(prefix + f"/generations/{job}")
                assert reply.status_code == 200, reply.text
                validate_schema("Job", reply.json())
                assert reply.json()["stage"] == "INFERENCE"
                assert reply.json()["progress_percent"] == 42
                assert reply.json()["reserved_credit_units"] == 10
                assert reply.json()["outputs"][0]["asset_id"] is None
                assert not reply.json()["can_cancel"]
                reply = client.get(prefix + f"/generations/{done}")
                assert reply.status_code == 200, reply.text
                assert reply.json()["charged_credit_units"] == 7
                assert reply.json()["outputs"][0]["asset_id"] == str(visible)
                reply = client.get(prefix + "/generations?limit=1")
                validate_schema("JobPage", reply.json())
                assert reply.json()["items"][0]["id"] == str(done)
                page = client.get(
                    prefix + "/generations?limit=1&cursor=" + reply.json()["next_cursor"]
                )
                assert page.json()["items"][0]["id"] == str(job)
                assert client.get(prefix + f"/generations/{foreign}").status_code == 404
                assert (
                    client.get(f"/api/v1/organizations/{other_org}/generations").status_code == 404
                )
                conn.execute(
                    text("""
                    UPDATE assets.media_assets SET expires_at=now()-interval '1 second'
                    WHERE id=:id
                """),
                    {"id": visible},
                )
                assert (
                    client.get(prefix + f"/generations/{done}").json()["outputs"][0]["asset_id"]
                    is None
                )
                conn.execute(
                    text("""
                    UPDATE iam.organization_members SET active=false WHERE org_id=:org
                """),
                    {"org": org},
                )
                assert client.get(prefix + "/generations").status_code == 404
        finally:
            tx.rollback()


def test_consolidated_api_privileges(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            user, org = _insert_project_owner(conn)
            other, other_org = _insert_project_owner(conn)
            asset = uuid7()
            conn.execute(
                text("""
                INSERT INTO assets.media_assets(id,org_id,kind,origin,status)
                VALUES (:id,:org,'IMAGE','UPLOAD','QUARANTINED')
            """),
                {"id": asset, "org": org},
            )
            conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
            for relation, column, privilege in [
                ("iam.users", "password_hash", "SELECT"),
                ("assets.media_objects", "object_key", "SELECT"),
                ("catalog.model_workflows", "workflow_ref", "SELECT"),
                ("jobs.generation_quotes", "spec", "SELECT"),
                ("assets.media_assets", "status", "UPDATE"),
                ("assets.media_assets", "created_at", "UPDATE"),
                ("assets.storage_usage", "quota_bytes", "UPDATE"),
                ("assets.storage_usage", "revision", "UPDATE"),
                ("commerce.credit_ledger_entries", "id", "INSERT"),
            ]:
                assert not conn.execute(
                    text("""
                    SELECT has_column_privilege(current_user,:r,:c,:p)
                """),
                    {"r": relation, "c": column, "p": privilege},
                ).scalar_one()
            assert not conn.execute(
                text("""
                SELECT has_schema_privilege(current_user,'learning','USAGE')
                    OR has_schema_privilege(current_user,'assets','CREATE')
                    OR pg_has_role(current_user,'axora_lock_executor','MEMBER')
            """)
            ).scalar_one()
            assert conn.execute(
                text("""
                SELECT assets.runtime_lock_media(:org,:actor,:asset)
            """),
                {"org": org, "actor": user, "asset": asset},
            ).scalar_one()
            assert not conn.execute(
                text("""
                SELECT assets.runtime_lock_media(:org,:actor,:asset)
            """),
                {"org": org, "actor": other, "asset": asset},
            ).scalar_one()
            assert not conn.execute(
                text("""
                SELECT assets.runtime_lock_storage(:org,:actor)
            """),
                {"org": other_org, "actor": user},
            ).scalar_one()
        finally:
            tx.rollback()


def test_runtime_lock_serializes_media_lifecycle(database):
    _, engine = database
    with engine.begin() as conn:
        user, org = _insert_project_owner(conn)
        asset = uuid7()
        conn.execute(
            text("""
            INSERT INTO assets.media_assets(id,org_id,kind,origin,status)
            VALUES (:id,:org,'IMAGE','UPLOAD','QUARANTINED')
        """),
            {"id": asset, "org": org},
        )
    with engine.begin() as locker:
        locker.execute(text("SET LOCAL ROLE axora_api_runtime"))
        assert locker.execute(
            text("""
            SELECT assets.runtime_lock_media(:org,:actor,:asset)
        """),
            {"org": org, "actor": user, "asset": asset},
        ).scalar_one()
        with pytest.raises(SQLAlchemyError) as rejected:
            with engine.begin() as writer:
                writer.execute(text("SET LOCAL lock_timeout='100ms'"))
                writer.execute(
                    text("""
                    UPDATE assets.media_assets SET status='ACTIVE' WHERE id=:id
                """),
                    {"id": asset},
                )
        assert getattr(rejected.value.orig, "sqlstate", None) == "55P03"
    with engine.begin() as writer:
        assert (
            writer.execute(
                text("""
            UPDATE assets.media_assets SET status='ACTIVE' WHERE id=:id RETURNING status
        """),
                {"id": asset},
            ).scalar_one()
            == "ACTIVE"
        )


def test_phase6_email_verification_challenge(database):
    _, engine = database
    user_id = uuid7()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO iam.users(id,email_normalized,status) VALUES (:id,:email,'ACTIVE')"),
            {"id": user_id, "email": f"{user_id}@example.invalid"},
        )
        assert start_verified_ordinary_session(conn, authenticated_user_id=user_id) is None
        old = issue_email_verification(conn, user_id=user_id)
        assert old is not None
        new = issue_email_verification(conn, user_id=user_id)
        assert new is not None and old.challenge_id != new.challenge_id
        stored = conn.execute(
            text("SELECT secret_hash FROM iam.auth_challenges WHERE id=:id"),
            {"id": new.challenge_id},
        ).scalar_one()
        assert len(stored) == 64 and stored not in new.token.get_secret_value()
        assert not consume_email_verification(conn, token=old.token)
        assert not consume_email_verification(conn, token=SecretStr("malformed"))
        assert not consume_email_verification(
            conn, token=SecretStr(f"{new.challenge_id}.{'A' * 43}")
        )
        assert consume_email_verification(conn, token=new.token)
        assert not consume_email_verification(conn, token=new.token)
        assert issue_email_verification(conn, user_id=user_id) is None
        assert (
            conn.execute(
                text("SELECT count(*) FROM iam.sessions WHERE user_id=:id"), {"id": user_id}
            ).scalar_one()
            == 0
        )
        session = start_verified_ordinary_session(conn, authenticated_user_id=user_id)
        assert session is not None
        assert is_active_ordinary_session(conn, user_id=user_id, session_id=session.session_id)
        expired_user = uuid7()
        conn.execute(
            text("INSERT INTO iam.users(id,email_normalized,status) VALUES (:id,:email,'ACTIVE')"),
            {"id": expired_user, "email": f"{expired_user}@example.invalid"},
        )
        expired = issue_email_verification(conn, user_id=expired_user)
        assert expired is not None
        conn.execute(
            text(
                "UPDATE iam.auth_challenges SET expires_at=clock_timestamp()-interval '1 second' "
                "WHERE id=:id"
            ),
            {"id": expired.challenge_id},
        )
        assert not consume_email_verification(conn, token=expired.token)
        assert start_verified_ordinary_session(conn, authenticated_user_id=expired_user) is None


def test_phase6_session_rotation_revocation_and_mfa_gate(database):
    _, engine = database
    user, other = uuid7(), uuid7()
    with engine.begin() as conn:
        for uid in (user, other):
            conn.execute(
                text("""
                INSERT INTO iam.users(id,email_normalized,status,email_verified_at)
                VALUES (:id,:email,'ACTIVE',clock_timestamp())
                """),
                {"id": uid, "email": f"{uid}@example.invalid"},
            )
        original = start_verified_ordinary_session(conn, authenticated_user_id=user)
        independent = start_verified_ordinary_session(conn, authenticated_user_id=user)
        assert original is not None and independent is not None
        row = conn.execute(
            text("SELECT refresh_token_hash,csrf_token_hash FROM iam.sessions WHERE id=:id"),
            {"id": original.session_id},
        ).one()
        assert len(row[0]) == len(row[1]) == 64
        assert row[0] != original.refresh.get_secret_value()
        assert row[1] != original.csrf.get_secret_value()
        assert not revoke_own_family(conn, user_id=other, session_id=original.session_id)
        denied = rotate_ordinary_session(
            conn, refresh=original.refresh, csrf_cookie=original.csrf, csrf_header=independent.csrf
        )
        assert denied.status == "DENIED"
        rotated = rotate_ordinary_session(
            conn, refresh=original.refresh, csrf_cookie=original.csrf, csrf_header=original.csrf
        )
        new = rotated.credentials
        assert rotated.status == "ROTATED" and new is not None
        assert new.family_id == original.family_id
        assert new.family_expires_at == original.family_expires_at
        assert new.refresh.get_secret_value() != original.refresh.get_secret_value()
        assert new.csrf.get_secret_value() != original.csrf.get_secret_value()
        assert not is_active_ordinary_session(conn, user_id=user, session_id=original.session_id)
        assert is_active_ordinary_session(conn, user_id=user, session_id=new.session_id)
        assert not is_active_ordinary_session(conn, user_id=other, session_id=new.session_id)
        denied = rotate_ordinary_session(
            conn, refresh=original.refresh, csrf_cookie=new.csrf, csrf_header=new.csrf
        )
        assert denied.status == "DENIED"
        assert is_active_ordinary_session(conn, user_id=user, session_id=new.session_id)
        replay = rotate_ordinary_session(
            conn, refresh=original.refresh, csrf_cookie=original.csrf, csrf_header=original.csrf
        )
        assert replay.status == "REPLAY_REVOKED" and replay.credentials is None
        assert not is_active_ordinary_session(conn, user_id=user, session_id=new.session_id)
        assert is_active_ordinary_session(conn, user_id=user, session_id=independent.session_id)
        assert revoke_own_family(conn, user_id=user, session_id=independent.session_id)
        assert not is_active_ordinary_session(conn, user_id=user, session_id=independent.session_id)
        before_mfa = start_verified_ordinary_session(conn, authenticated_user_id=user)
        assert before_mfa is not None
        conn.execute(
            text("""
                INSERT INTO iam.mfa_factors(id,user_id,kind,secret_ref,verified_at)
                VALUES (:id,:user,'TOTP','synthetic-test-reference',clock_timestamp())
                """),
            {"id": uuid7(), "user": user},
        )
        assert start_verified_ordinary_session(conn, authenticated_user_id=user) is None
        assert not is_active_ordinary_session(conn, user_id=user, session_id=before_mfa.session_id)
        assert (
            rotate_ordinary_session(
                conn,
                refresh=before_mfa.refresh,
                csrf_cookie=before_mfa.csrf,
                csrf_header=before_mfa.csrf,
            ).status
            == "DENIED"
        )
        conn.execute(
            text("INSERT INTO iam.roles(code) VALUES ('TECHNICAL_ADMIN') ON CONFLICT DO NOTHING")
        )
        conn.execute(
            text("INSERT INTO iam.user_roles(user_id,role_code) VALUES (:id,'TECHNICAL_ADMIN')"),
            {"id": other},
        )
        assert start_verified_ordinary_session(conn, authenticated_user_id=other) is None


def test_phase6_concurrent_refresh_replay(database):
    _, engine = database
    uid = uuid7()
    with engine.begin() as conn:
        conn.execute(
            text("""
            INSERT INTO iam.users(id,email_normalized,status,email_verified_at)
            VALUES (:id,:email,'ACTIVE',clock_timestamp())
            """),
            {"id": uid, "email": f"{uid}@example.invalid"},
        )
        session = start_verified_ordinary_session(conn, authenticated_user_id=uid)
        assert session is not None
    gate = Barrier(2)

    def rotate():
        with engine.begin() as conn:
            gate.wait(timeout=10)
            return rotate_ordinary_session(
                conn, refresh=session.refresh, csrf_cookie=session.csrf, csrf_header=session.csrf
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(rotate)
        second = pool.submit(rotate)
        results = [first.result(timeout=20), second.result(timeout=20)]
    assert sorted(result.status for result in results) == ["REPLAY_REVOKED", "ROTATED"]
    with engine.begin() as conn:
        assert (
            conn.execute(
                text("""
            SELECT count(*) FROM iam.sessions WHERE family_id=:family AND revoked_at IS NULL
            """),
                {"family": session.family_id},
            ).scalar_one()
            == 0
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM iam.sessions WHERE family_id=:family"),
                {"family": session.family_id},
            ).scalar_one()
            == 2
        )


def test_phase6_pending_registration_password_login_and_jwt_revocation(database):
    _, engine = database
    passwords = Passwords()
    tokens = AccessTokens(SecretStr(secrets.token_urlsafe(32)))
    password = SecretStr("synthetic test registration password")
    email = f"{uuid7()}@example.com"
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            existing = conn.execute(
                text("SELECT id FROM commerce.subscription_plans WHERE code='FREE'")
            ).scalar_one_or_none()
            if existing is None:
                _published_free_plan(conn)
            kwargs = dict(
                passwords=passwords,
                email=email,
                password=password,
                display_name=None,
                terms_version="test-v1",
                current_terms_version="test-v1",
                region="IN",
                currency="INR",
            )
            with pytest.raises(ValueError):
                register_pending_verification(conn, **{**kwargs, "terms_version": "old"})
            assert (
                conn.execute(
                    text("SELECT count(*) FROM iam.users WHERE email_normalized=:email"),
                    {"email": email},
                ).scalar_one()
                == 0
            )
            pending = register_pending_verification(conn, **kwargs)
            user_id = pending.workspace.user_id
            assert (
                conn.execute(
                    text("SELECT email_verified_at FROM iam.users WHERE id=:id"), {"id": user_id}
                ).scalar_one()
                is None
            )
            encoded = conn.execute(
                text("SELECT password_hash FROM iam.users WHERE id=:id"), {"id": user_id}
            ).scalar_one()
            assert encoded.startswith("$argon2id$") and password.get_secret_value() not in encoded
            with pytest.raises(ProvisioningConflict):
                register_pending_verification(conn, **kwargs)
            assert (
                authenticate_ordinary_password(
                    conn, passwords=passwords, email=email, password=password
                )
                is None
            )
            assert consume_email_verification(conn, token=pending.verification.token)
            assert (
                authenticate_ordinary_password(
                    conn, passwords=passwords, email=email, password=SecretStr("wrong password")
                )
                is None
            )
            assert (
                authenticate_ordinary_password(
                    conn, passwords=passwords, email="unknown@example.com", password=password
                )
                is None
            )
            session = authenticate_ordinary_password(
                conn, passwords=passwords, email=email.upper(), password=password
            )
            assert session is not None and session.user_id == user_id
            issued = tokens.issue(session)
            assert authenticate_access(conn, tokens=tokens, access=issued.token) is not None
            rotated = rotate_ordinary_session(
                conn, refresh=session.refresh, csrf_cookie=session.csrf, csrf_header=session.csrf
            )
            assert rotated.status == "ROTATED" and rotated.credentials is not None
            assert authenticate_access(conn, tokens=tokens, access=issued.token) is None
            new_access = tokens.issue(rotated.credentials)
            assert authenticate_access(conn, tokens=tokens, access=new_access.token) is not None
            assert revoke_own_family(
                conn, user_id=user_id, session_id=rotated.credentials.session_id
            )
            assert authenticate_access(conn, tokens=tokens, access=new_access.token) is None
        finally:
            tx.rollback()


def test_phase6_d104_registration_http_flow(database, monkeypatch):
    from sqlalchemy import event

    from axora_api.identity.registration import RegistrationService, RetryableDelivery

    monkeypatch.setattr("axora_api.identity.registration.monotonic", lambda: 120.0)

    url, admin = database
    with admin.begin() as conn:
        if (
            conn.execute(
                text("SELECT id FROM commerce.subscription_plans WHERE code='FREE'")
            ).scalar_one_or_none()
            is None
        ):
            _published_free_plan(conn)
    identity = create_engine(url, hide_parameters=True)

    @event.listens_for(identity, "begin")
    def assume_registration_role(conn):
        conn.exec_driver_sql("SET LOCAL ROLE axora_registration_runtime")

    class Mailbox:
        def __init__(self):
            self.sent = []
            self.attempts = 0
            self.retry = True

        def send(self, email, challenge):
            self.attempts += 1
            # Observe row from a distinct transaction: delivery must follow commit.
            with admin.connect() as conn:
                assert (
                    conn.execute(
                        text("SELECT count(*) FROM iam.auth_challenges WHERE id=:id"),
                        {"id": challenge.challenge_id},
                    ).scalar_one()
                    == 1
                )
            if self.retry:
                self.retry = False
                raise RetryableDelivery()
            self.sent.append((email, challenge))

    mailbox = Mailbox()
    service = RegistrationService(
        engine=identity,
        delivery=mailbox,
        origin="https://axora.test",
        terms_version="test-v1",
        region="IN",
        currency="INR",
    )
    app = create_app(Settings(database_url=SecretStr(url)), registration=service)
    email = f"{uuid7()}@example.com"
    headers = {"Origin": service.origin}
    body = {"email": email, "password": "synthetic password only", "terms_version": "test-v1"}
    register = "/api/v1/auth/registration-requests"
    resend = "/api/v1/auth/resend-verification"
    verify = "/api/v1/auth/verify-email"
    try:
        with TestClient(app) as client:
            for origin in (None, "null", "http://axora.test", "https://foreign.test"):
                denied = client.post(
                    register, json=body, headers={"Origin": origin} if origin else {}
                )
                assert denied.status_code == 403
            assert (
                client.post(register, headers=headers, json={**body, "role": "ADMIN"}).status_code
                == 422
            )
            assert (
                client.post(
                    register, headers=headers, json={**body, "display_name": None}
                ).status_code
                == 422
            )
            assert (
                client.post(
                    register, headers=headers, json={**body, "terms_version": "old"}
                ).status_code
                == 400
            )
            response = client.post(register, headers=headers, json=body)
            assert response.status_code == 202, response.text
            assert response.json() == {"verification_required": True}
            assert response.headers["cache-control"] == "no-store"
            assert "set-cookie" not in response.headers
            assert mailbox.attempts == 2 and len(mailbox.sent) == 1
            original = mailbox.sent[0][1]
            duplicate = client.post(
                register,
                headers=headers,
                json={**body, "email": email.upper(), "password": "different password"},
            )
            assert duplicate.status_code == 202 and duplicate.json() == response.json()
            assert len(mailbox.sent) == 1
            # Immediate resend suppressed; generic empty acknowledgement.
            assert client.post(resend, headers=headers, json={"email": email}).status_code == 202
            assert len(mailbox.sent) == 1
            with admin.begin() as conn:
                user = conn.execute(
                    text("SELECT id FROM iam.users WHERE email_normalized=:email"), {"email": email}
                ).scalar_one()
                assert (
                    authenticate_ordinary_password(
                        conn,
                        passwords=service.passwords,
                        email=email,
                        password=SecretStr(body["password"]),
                    )
                    is None
                )
                conn.execute(
                    text(
                        "UPDATE iam.auth_challenges SET created_at=clock_timestamp()"
                        "-interval '61 seconds' WHERE id=:id"
                    ),
                    {"id": original.challenge_id},
                )
            assert client.post(resend, headers=headers, json={"email": email}).content == b""
            assert len(mailbox.sent) == 2
            fresh = mailbox.sent[1][1]
            old_request = {"token": original.token.get_secret_value()}
            assert client.post(verify, headers=headers, json=old_request).status_code == 400
            new_request = {"token": fresh.token.get_secret_value()}
            result = client.post(verify, headers=headers, json=new_request)
            assert result.status_code == 204 and result.content == b""
            assert "set-cookie" not in result.headers
            assert client.post(verify, headers=headers, json=new_request).status_code == 400
            assert client.post(resend, headers=headers, json={"email": email}).status_code == 202
            assert client.post(resend, headers=headers, json={"email": email}).status_code == 429
            unknown = client.post(resend, headers=headers, json={"email": "unknown@example.com"})
            assert unknown.status_code == 202 and unknown.content == b""
            assert len(mailbox.sent) == 2
            with admin.begin() as conn:
                assert (
                    conn.execute(
                        text("SELECT email_verified_at FROM iam.users WHERE id=:id"), {"id": user}
                    ).scalar_one()
                    is not None
                )
                assert (
                    conn.execute(
                        text("SELECT count(*) FROM iam.sessions WHERE user_id=:id"), {"id": user}
                    ).scalar_one()
                    == 0
                )
                assert (
                    authenticate_ordinary_password(
                        conn,
                        passwords=service.passwords,
                        email=email,
                        password=SecretStr("different password"),
                    )
                    is None
                )
                assert (
                    authenticate_ordinary_password(
                        conn,
                        passwords=service.passwords,
                        email=email,
                        password=SecretStr(body["password"]),
                    )
                    is not None
                )
        with identity.begin() as conn:
            for relation, column, privilege in [
                ("iam.users", "password_hash", "SELECT"),
                ("iam.users", "status", "UPDATE"),
                ("iam.sessions", "id", "INSERT"),
                ("commerce.plan_versions", "id", "UPDATE"),
                ("commerce.credit_ledger_entries", "id", "INSERT"),
            ]:
                assert not conn.execute(
                    text("SELECT has_column_privilege(current_user,:r,:c,:p)"),
                    {"r": relation, "c": column, "p": privilege},
                ).scalar_one()
            assert not conn.execute(
                text("SELECT pg_has_role(current_user,'axora_lock_executor','MEMBER')")
            ).scalar_one()
        with admin.begin() as conn:
            conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
            assert not conn.execute(
                text(
                    "SELECT has_column_privilege(current_user,'iam.auth_challenges',"
                    "'secret_hash','SELECT')"
                )
            ).scalar_one()
            assert not conn.execute(
                text(
                    "SELECT has_function_privilege(current_user,"
                    "'commerce.registration_free_plan()','EXECUTE')"
                )
            ).scalar_one()
    finally:
        identity.dispose()


def test_phase6_browser_session_http_and_tenant_boundary(database, monkeypatch):
    from sqlalchemy import event

    from axora_api.identity.browser_sessions import BrowserSessions

    monkeypatch.setattr("axora_api.identity.registration.monotonic", lambda: 120.0)
    url, admin = database
    email = f"{uuid7()}@example.com"
    password = SecretStr("unique synthetic password")
    svc_engine = create_engine(url, hide_parameters=True)

    @event.listens_for(svc_engine, "begin")
    def assume_session_role(conn):
        conn.exec_driver_sql("SET LOCAL ROLE axora_session_runtime")

    svc = BrowserSessions(
        engine=svc_engine,
        signing_key=SecretStr(secrets.token_urlsafe(32)),
        origin="https://axora.test",
    )
    with admin.begin() as conn:
        if (
            conn.execute(
                text("SELECT id FROM commerce.subscription_plans WHERE code='FREE'")
            ).scalar_one_or_none()
            is None
        ):
            _published_free_plan(conn)
        pending = register_pending_verification(
            conn,
            passwords=svc.passwords,
            email=email,
            password=password,
            display_name=None,
            terms_version="test",
            current_terms_version="test",
            region="IN",
            currency="INR",
        )
        other, foreign_org = _insert_project_owner(conn)
        assert other != pending.workspace.user_id
        conn.execute(
            text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"), {"id": other}
        )
        foreign_session = start_verified_ordinary_session(conn, authenticated_user_id=other)
        assert foreign_session is not None
    app = create_app(Settings(database_url=SecretStr(url)), browser_sessions=svc)

    @event.listens_for(app.state.engine, "begin")
    def assume_business_role(conn):
        conn.exec_driver_sql("SET LOCAL ROLE axora_api_runtime")

    auth = "/api/v1/auth/"
    login_body = {"email": email, "password": password.get_secret_value()}
    origin = {"Origin": svc.origin}

    def snapshot(client):
        return {
            key: client.cookies.get(key) for key in ("axora_access", "axora_refresh", "axora_csrf")
        }

    def csrf(client):
        return {**origin, "X-CSRF-Token": client.cookies.get("axora_csrf")}

    def explicit_cookie(values):
        return "; ".join(f"{k}={v}" for k, v in values.items())

    try:
        with TestClient(app, base_url=svc.origin) as client:
            assert client.post(auth + "login", json=login_body).status_code == 403
            assert client.post(auth + "login", json=login_body, headers=origin).status_code == 401
            with admin.begin() as conn:
                assert consume_email_verification(conn, token=pending.verification.token)
            wrong = client.post(
                auth + "login", json={**login_body, "password": "incorrect"}, headers=origin
            )
            assert wrong.status_code == 401 and "set-cookie" not in wrong.headers
            response = client.post(auth + "login", json=login_body, headers=origin)
            assert response.status_code == 200, response.text
            validate_schema("LoginResult", response.json())
            assert response.json()["organization"]["id"] == str(pending.workspace.org_id)
            assert response.json()["mfa_required"] is False
            first = snapshot(client)
            assert first["axora_access"] not in response.text
            assert first["axora_refresh"] not in response.text
            assert len(response.headers.get_list("set-cookie")) == 3
            assert response.json()["csrf_token"] == first["axora_csrf"]
            assert response.headers["cache-control"] == "no-store"
            assert client.get("/api/v1/organizations").status_code == 200
            assert client.get(f"/api/v1/organizations/{foreign_org}").status_code == 404
            assert (
                client.get(
                    "/api/v1/organizations",
                    headers={"Cookie": "axora_access=bad; axora_access=" + first["axora_access"]},
                ).status_code
                == 401
            )
            org_path = f"/api/v1/organizations/{pending.workspace.org_id}/projects"
            project_headers = {"Idempotency-Key": "session-auth-project-01"}
            assert (
                client.post(
                    org_path,
                    json={"name": "Session test"},
                    headers={
                        **project_headers,
                        "X-CSRF-Token": "wrong",
                        **origin,
                    },
                ).status_code
                == 403
            )
            assert (
                client.post(
                    org_path,
                    json={"name": "Session test"},
                    headers={
                        **project_headers,
                        "X-CSRF-Token": first["axora_csrf"],
                        "Origin": "https://foreign.test",
                    },
                ).status_code
                == 403
            )
            created = client.post(
                org_path,
                json={"name": "Session test"},
                headers={
                    **project_headers,
                    **csrf(client),
                },
            )
            assert created.status_code == 201, created.text
            current = client.get(auth + "sessions")
            assert current.status_code == 200
            validate_schema("SessionPage", current.json())
            current_id = next(item["id"] for item in current.json()["items"] if item["current"])
            # Independent device, same account.
            with TestClient(app, base_url=svc.origin) as second:
                assert (
                    second.post(auth + "login", json=login_body, headers=origin).status_code == 200
                )
                other_id = next(
                    item["id"]
                    for item in second.get(auth + "sessions").json()["items"]
                    if item["current"]
                )
                assert other_id != current_id
                page = client.get(auth + "sessions", params={"limit": 1})
                assert page.json()["next_cursor"]
                assert (
                    client.get(
                        auth + "sessions", params={"cursor": page.json()["next_cursor"]}
                    ).status_code
                    == 200
                )
                assert (
                    client.delete(
                        auth + "sessions/" + str(foreign_session.session_id), headers=csrf(client)
                    ).status_code
                    == 404
                )
                revoked = client.delete(auth + "sessions/" + other_id, headers=csrf(client))
                assert revoked.status_code == 204 and "set-cookie" not in revoked.headers
                assert second.get("/api/v1/organizations").status_code == 401
            wrong_refresh = client.post(auth + "refresh", headers={**origin, "X-CSRF-Token": "bad"})
            assert wrong_refresh.status_code == 403
            rotated = client.post(auth + "refresh", headers=csrf(client))
            assert rotated.status_code == 200, rotated.text
            validate_schema("AuthenticatedSession", rotated.json())
            assert rotated.json()["refresh_expires_at"] == response.json()["refresh_expires_at"]
            new = snapshot(client)
            assert all(new[k] != first[k] for k in first)
            with TestClient(app, base_url=svc.origin) as replay:
                assert (
                    replay.get(
                        "/api/v1/organizations",
                        headers={
                            "Cookie": explicit_cookie(first),
                        },
                    ).status_code
                    == 401
                )
                old = replay.post(
                    auth + "refresh",
                    headers={
                        **origin,
                        "X-CSRF-Token": first["axora_csrf"],
                        "Cookie": explicit_cookie(first),
                    },
                )
                assert old.status_code == 401
            assert client.get("/api/v1/organizations").status_code == 401
            # Login allowance: five attempts per email incl. unverified and wrong password.
            assert client.post(auth + "login", json=login_body, headers=origin).status_code == 200
            final = client.post(auth + "logout", headers=csrf(client))
            assert final.status_code == 204 and len(final.headers.get_list("set-cookie")) == 3
            assert all("Max-Age=0" in cookie for cookie in final.headers.get_list("set-cookie"))
            assert client.get("/api/v1/organizations").status_code == 401
        with admin.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO iam.mfa_factors(id,user_id,kind,secret_ref,verified_at)
                VALUES (:id,:user,'TOTP','test-secret-ref',now())
            """),
                {"id": uuid7(), "user": pending.workspace.user_id},
            )
            assert is_active_ordinary_session(
                conn, user_id=other, session_id=foreign_session.session_id
            )
        monkeypatch.setattr("axora_api.identity.registration.monotonic", lambda: 180.0)
        with TestClient(app, base_url=svc.origin) as mfa:
            result = mfa.post(auth + "login", headers=origin, json=login_body)
            assert result.status_code == 401 and "set-cookie" not in result.headers
        with svc_engine.begin() as conn:
            for relation, column, privilege in [
                ("iam.users", "status", "UPDATE"),
                ("iam.sessions", "mfa_verified_at", "UPDATE"),
                ("iam.user_roles", "role_code", "INSERT"),
            ]:
                assert not conn.execute(
                    text("SELECT has_column_privilege(current_user,:r,:c,:p)"),
                    {"r": relation, "c": column, "p": privilege},
                ).scalar_one()
            assert not conn.execute(
                text("SELECT has_schema_privilege(current_user,'commerce','USAGE')")
            ).scalar_one()
        with admin.begin() as conn:
            assert not conn.execute(
                text(
                    "SELECT has_column_privilege('axora_session_runtime',"
                    "'commerce.credit_ledger_entries','id','INSERT')"
                )
            ).scalar_one()
            conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
            assert not conn.execute(
                text(
                    "SELECT has_column_privilege(current_user,'iam.sessions',"
                    "'refresh_token_hash','SELECT')"
                )
            ).scalar_one()
    finally:
        svc_engine.dispose()


def test_phase6_recovery_mfa_rbac_integrated(database, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from urllib.parse import parse_qs, urlsplit

    from sqlalchemy import event

    from axora_api.identity.browser_sessions import BrowserSessions
    from axora_api.identity.permission_catalog import PERMISSIONS
    from axora_api.identity.rbac import RbacService, require_permission
    from axora_api.identity.recovery_mfa import totp

    ticks = [120.0]
    now = [datetime.now(UTC)]
    monkeypatch.setattr("axora_api.identity.registration.monotonic", lambda: ticks[0])
    monkeypatch.setattr("axora_api.identity.recovery_mfa._now", lambda _: now[0])

    class Secrets:
        def __init__(self):
            self.values = {}

        def put(self, secret):
            ref = str(uuid7())
            self.values[ref] = secret
            return ref

        def get(self, ref):
            return self.values.get(ref)

    class Mail:
        def __init__(self):
            self.sent = []

        def send(self, email, challenge):
            self.sent.append((email, challenge))

    url, admin = database
    sessions = create_engine(url, hide_parameters=True)
    roles = create_engine(url, hide_parameters=True)

    @event.listens_for(sessions, "begin")
    def session_role(conn):
        conn.exec_driver_sql("SET LOCAL ROLE axora_session_runtime")

    @event.listens_for(roles, "begin")
    def rbac_role(conn):
        conn.exec_driver_sql("SET LOCAL ROLE axora_rbac_runtime")

    vault, mail = Secrets(), Mail()
    svc = BrowserSessions(
        engine=sessions,
        signing_key=SecretStr(secrets.token_urlsafe(32)),
        origin="https://axora.test",
        factor_secrets=vault,
        recovery_delivery=mail,
    )
    app = create_app(
        Settings(database_url=SecretStr(url)), browser_sessions=svc, rbac=RbacService(roles)
    )
    password = "synthetic unique passphrase"
    with admin.begin() as conn:
        if (
            conn.execute(
                text("SELECT id FROM commerce.subscription_plans WHERE code='FREE'")
            ).scalar_one_or_none()
            is None
        ):
            _published_free_plan(conn)
        fixture = []
        for _ in range(2):
            email = f"{uuid7()}@example.com"
            pending = register_pending_verification(
                conn,
                passwords=svc.passwords,
                email=email,
                password=SecretStr(password),
                display_name=None,
                terms_version="test",
                current_terms_version="test",
                region="IN",
                currency="INR",
            )
            assert consume_email_verification(conn, token=pending.verification.token)
            fixture.append((email, pending.workspace.user_id))
    origin = {"Origin": svc.origin}
    prefix = "/api/v1/auth/"

    def login(client, email, pw=password):
        return client.post(prefix + "login", headers=origin, json={"email": email, "password": pw})

    def csrf(client):
        return {**origin, "X-CSRF-Token": client.cookies.get("axora_csrf")}

    def step():
        ticks[0] += 60
        now[0] += timedelta(seconds=30)

    def code(secret):
        return totp(secret, int(now[0].timestamp()) // 30)

    def enroll(client, email):
        assert login(client, email).status_code == 200
        result = client.post(prefix + "mfa/setup", headers=csrf(client))
        assert result.status_code == 200, result.text
        validate_schema("MfaSetup", result.json())
        secret = SecretStr(parse_qs(urlsplit(result.json()["provisioning_uri"]).query)["secret"][0])
        # Password session remains valid during pending enrollment.
        assert client.get(prefix + "sessions").status_code == 200
        challenge = {"challenge_id": result.json()["challenge_id"], "code": code(secret)}
        result = client.post(prefix + "mfa/verify", headers=origin, json=challenge)
        assert result.status_code == 200, result.text
        validate_schema("LoginResult", result.json())
        assert client.post(prefix + "mfa/verify", headers=origin, json=challenge).status_code == 401
        return secret

    try:
        email_a, user_a = fixture[0]
        email_b, user_b = fixture[1]
        with TestClient(app, base_url=svc.origin) as a, TestClient(app, base_url=svc.origin) as b:
            secret_a = enroll(a, email_a)
            secret_b = enroll(b, email_b)
            # Ordinary MFA user cannot use the staff directory.
            assert a.get("/api/v1/admin/users").status_code == 403
            # First super-admin must be bootstrapped offline, not via public API.
            with admin.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO iam.user_roles(user_id,role_code) VALUES (:id,'SUPER_ADMIN')"
                    ),
                    {"id": user_a},
                )
            # Super-admin alone does not have support or other operational permissions.
            assert a.get("/api/v1/admin/users").status_code == 403
            assignment = f"/api/v1/admin/users/{user_b}/roles"
            payload = {
                "role_code": "SUPPORT_AGENT",
                "reason": "Synthetic approved support duty",
                "enabled": True,
            }
            headers = {**csrf(a), "Idempotency-Key": "rbac-assign-test-001"}
            assert a.put(assignment, headers=headers, json=payload).status_code == 204
            assert a.put(assignment, headers=headers, json=payload).status_code == 204
            assert (
                a.put(assignment, headers=headers, json={**payload, "enabled": False}).status_code
                == 409
            )
            assert b.get(prefix + "sessions").status_code == 401
            step()
            challenge = login(b, email_b)
            assert challenge.status_code == 200 and challenge.json()["mfa_required"] is True
            assert "set-cookie" not in challenge.headers
            verify = {"challenge_id": challenge.json()["mfa_challenge_id"], "code": code(secret_b)}
            assert b.post(prefix + "mfa/verify", headers=origin, json=verify).status_code == 200
            assert b.post(prefix + "mfa/verify", headers=origin, json=verify).status_code == 401
            directory = b.get("/api/v1/admin/users")
            assert directory.status_code == 200, directory.text
            validate_schema("AdminUserPage", directory.json())
            assert email_a not in directory.text and email_b not in directory.text
            assert (
                b.put(
                    assignment,
                    headers={**csrf(b), "Idempotency-Key": "rbac-assign-test-002"},
                    json=payload,
                ).status_code
                == 403
            )
            # Validate every approved permission against actual live session and DB mapping.
            claims = svc.tokens.verify(SecretStr(b.cookies.get("axora_access")))
            assert claims is not None
            with roles.begin() as conn:
                for permission, allowed in PERMISSIONS.items():
                    if "SUPPORT_AGENT" in allowed:
                        require_permission(conn, claims, permission)
                    else:
                        with pytest.raises(Exception) as error:
                            require_permission(conn, claims, permission)
                        assert error.value.status == 403
            assert b.post(prefix + "refresh", headers=csrf(b)).status_code == 200
            assert b.get("/api/v1/admin/users").status_code == 200
            # Password reset retains MFA and revokes all old sessions without new cookies.
            assert (
                b.post(
                    prefix + "password/forgot", headers=origin, json={"email": email_b}
                ).status_code
                == 202
            )
            assert (
                b.post(
                    prefix + "password/forgot",
                    headers=origin,
                    json={"email": "unknown@example.com"},
                ).status_code
                == 202
            )
            assert len(mail.sent) == 1
            token = mail.sent[0][1].token.get_secret_value()
            reset = {"token": token, "new_password": "replacement synthetic password"}
            result = b.post(prefix + "password/reset", headers=origin, json=reset)
            assert result.status_code == 204 and len(result.headers.get_list("set-cookie")) == 3
            assert b.post(prefix + "password/reset", headers=origin, json=reset).status_code == 400
            assert b.get("/api/v1/admin/users").status_code == 401
            step()
            assert login(b, email_b).status_code == 401
            result = login(b, email_b, reset["new_password"])
            assert result.status_code == 200 and result.json()["mfa_required"] is True
            assert (
                b.post(
                    prefix + "mfa/verify",
                    headers=origin,
                    json={
                        "challenge_id": result.json()["mfa_challenge_id"],
                        "code": code(secret_b),
                    },
                ).status_code
                == 200
            )
            assert b.get("/api/v1/admin/users").status_code == 200
            # Same TOTP timestep is not reusable even with a new password challenge.
            result = login(b, email_b, reset["new_password"])
            assert (
                b.post(
                    prefix + "mfa/verify",
                    headers=origin,
                    json={
                        "challenge_id": result.json()["mfa_challenge_id"],
                        "code": code(secret_b),
                    },
                ).status_code
                == 401
            )
            # Revocation is effective immediately, without a cached permission.
            assert (
                a.put(
                    assignment,
                    headers={**csrf(a), "Idempotency-Key": "rbac-revoke-test-001"},
                    json={**payload, "enabled": False},
                ).status_code
                == 204
            )
            assert b.get("/api/v1/admin/users").status_code == 401
            assert a.get("/api/v1/admin/users").status_code == 403
            assert secret_a.get_secret_value() not in str(mail.sent)
        with admin.begin() as conn:
            assert (
                conn.execute(
                    text("""
                SELECT count(*) FROM ops.audit_logs WHERE actor_user_id=:id
                  AND action='ROLE_ASSIGNMENT'
            """),
                    {"id": user_a},
                ).scalar_one()
                == 2
            )
            assert (
                conn.execute(
                    text("""
                SELECT count(*) FROM ops.audit_logs WHERE actor_user_id=:id
                  AND action='PASSWORD_RESET'
            """),
                    {"id": user_b},
                ).scalar_one()
                == 1
            )
            for role in ("axora_api_runtime", "axora_rbac_runtime", "axora_registration_runtime"):
                assert not conn.execute(
                    text("""
                    SELECT has_column_privilege(:role,'iam.users','password_hash','SELECT')
                """),
                    {"role": role},
                ).scalar_one()
    finally:
        sessions.dispose()
        roles.dispose()


def test_all_frozen_platform_permissions_against_each_role(database):
    from axora_api.errors import ApiError
    from axora_api.identity.access_tokens import AccessClaims
    from axora_api.identity.permission_catalog import PERMISSIONS
    from axora_api.identity.rbac import require_permission
    from axora_api.identity.session_store import start_proven_mfa_session

    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            user, _ = _insert_project_owner(conn)
            conn.execute(
                text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"), {"id": user}
            )
            conn.execute(
                text("""
                INSERT INTO iam.mfa_factors(id,user_id,kind,secret_ref,verified_at)
                VALUES (:id,:user,'TOTP','synthetic-ref-for-role-matrix',now())
            """),
                {"id": uuid7(), "user": user},
            )
            session = start_proven_mfa_session(conn, user_id=user)
            assert session is not None
            claims = AccessClaims(user, session.session_id, session.family_expires_at)
            role_codes = sorted({role for allowed in PERMISSIONS.values() for role in allowed})
            for selected in [[], *[[r] for r in role_codes], ["SUPPORT_AGENT", "FINANCE_ADMIN"]]:
                conn.execute(text("DELETE FROM iam.user_roles WHERE user_id=:id"), {"id": user})
                for role in selected:
                    conn.execute(
                        text("INSERT INTO iam.user_roles(user_id,role_code) VALUES (:id,:role)"),
                        {"id": user, "role": role},
                    )
                conn.execute(text("SET LOCAL ROLE axora_rbac_runtime"))
                for permission, allowed in PERMISSIONS.items():
                    if allowed.intersection(selected):
                        require_permission(conn, claims, permission)
                    else:
                        with pytest.raises(ApiError) as exc:
                            require_permission(conn, claims, permission)
                        assert exc.value.status == 403
                conn.execute(text("RESET ROLE"))
            # Adding an unauthorized DB role-permission row cannot override frozen allowlist.
            conn.execute(
                text("""
                INSERT INTO iam.role_permissions(role_code,permission_code)
                VALUES ('SUPER_ADMIN','finance.plans.read') ON CONFLICT DO NOTHING
            """)
            )
            conn.execute(text("DELETE FROM iam.user_roles WHERE user_id=:id"), {"id": user})
            conn.execute(
                text("INSERT INTO iam.user_roles(user_id,role_code) VALUES (:id,'SUPER_ADMIN')"),
                {"id": user},
            )
            conn.execute(text("SET LOCAL ROLE axora_rbac_runtime"))
            with pytest.raises(ApiError) as denied:
                require_permission(conn, claims, "finance.plans.read")
            assert denied.value.status == 403
        finally:
            tx.rollback()


def test_phase7_credit_balance_actual_projection(database):
    url, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            user, org = _insert_project_owner(conn)
            _, other = _insert_project_owner(conn)
            wallet = uuid7()
            conn.execute(
                text("INSERT INTO commerce.credit_wallets(id,org_id) VALUES (:id,:org)"),
                {"id": wallet, "org": org},
            )

            def fixture(kind, funding, available, reserved, frozen, expiry):
                allocation = uuid7()
                params = {
                    "id": allocation,
                    "org": org,
                    "wallet": wallet,
                    "kind": kind,
                    "funding": funding,
                    "units": available + reserved + frozen,
                    "available": available,
                    "reserved": reserved,
                    "frozen": frozen,
                    "expiry": expiry,
                    "source": str(allocation),
                }
                conn.execute(
                    text("""
                    INSERT INTO commerce.credit_allocations
                    (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,
                     issued_at,expires_at,source_key)
                    VALUES (:id,:org,:wallet,:kind,:kind,:funding,:units,
                    now()-interval '2 days',
                    CASE WHEN :expiry=0 THEN NULL
                         WHEN :expiry=1 THEN now()+interval '1 day'
                         ELSE now()-interval '1 day' END,:source)
                    """),
                    params,
                )
                conn.execute(
                    text("""
                    INSERT INTO commerce.credit_balances
                    (org_id,allocation_id,available_units,reserved_units,used_units,
                     frozen_units,expired_units,revoked_units)
                    VALUES (:org,:id,:available,:reserved,0,:frozen,0,0)
                    """),
                    params,
                )
                return allocation

            def test_session():
                conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
                try:
                    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                        yield session
                finally:
                    conn.execute(text("RESET ROLE"))

            app = create_app(Settings(database_url=SecretStr(url)))
            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}/credits/balance"
            with TestClient(app) as client:
                zero = client.get(prefix)
                assert zero.status_code == 200, zero.text
                assert set(zero.json().values()) == {0}
                fixture("SUBSCRIPTION", "PAID", 1000, 200, 0, 1)
                fixture("PURCHASED", "PAID", 2000, 0, 300, 0)
                fixture("FREE", "PROMOTIONAL", 500, 100, 0, 1)
                expired = fixture("PROMOTIONAL", "PROMOTIONAL", 900, 400, 0, 2)
                reply = client.get(prefix)
                assert reply.status_code == 200, reply.text
                validate_schema("Balance", reply.json())
                assert reply.headers["Cache-Control"] == "no-store"
                assert reply.json() == {
                    "paid_available_units": 3000,
                    "subscription_available_units": 1000,
                    "purchased_available_units": 2000,
                    "promotional_available_units": 500,
                    "reserved_units": 700,
                    "frozen_units": 300,
                }
                assert (
                    client.get(f"/api/v1/organizations/{other}/credits/balance").status_code == 404
                )
                conn.execute(
                    text("DELETE FROM commerce.credit_balances WHERE allocation_id=:id"),
                    {"id": expired},
                )
                assert client.get(prefix).status_code == 503
                conn.execute(
                    text("UPDATE iam.organization_members SET active=false WHERE org_id=:org"),
                    {"org": org},
                )
                assert client.get(prefix).status_code == 404
        finally:
            tx.rollback()


def _ledger_fixture(conn, amounts):
    user, org = _insert_project_owner(conn)
    wallet, model, version, workflow, pricing, pv = [uuid7() for _ in range(6)]
    conn.execute(
        text("INSERT INTO commerce.credit_wallets(id,org_id) VALUES (:w,:o)"), dict(w=wallet, o=org)
    )
    conn.execute(
        text("INSERT INTO catalog.ai_models(id,code,name) VALUES (:m,:code,'Ledger')"),
        dict(m=model, code=str(model)),
    )
    conn.execute(
        text("""INSERT INTO catalog.model_versions
        (id,model_id,version,config_version,display_name,capabilities,parameter_schema)
        VALUES (:v,:m,'fixture',1,'Ledger','{}','{}')"""),
        dict(v=version, m=model),
    )
    conn.execute(
        text("""INSERT INTO catalog.model_workflows
        (id,model_version_id,version,adapter,workflow_ref,sha256)
        VALUES (:w,:v,1,'fixture','internal',:sha)"""),
        dict(w=workflow, v=version, sha="a" * 64),
    )
    conn.execute(
        text("INSERT INTO catalog.pricing_rules(id,model_version_id,code) VALUES (:p,:v,:c)"),
        dict(p=pricing, v=version, c=str(pricing)),
    )
    conn.execute(
        text(
            "INSERT INTO catalog.pricing_rule_versions(id,rule_id,version,rules) "
            "VALUES (:v,:p,1,'{}')"
        ),
        dict(v=pv, p=pricing),
    )
    lots = []
    for kind, amount, seconds in amounts:
        allocation = uuid7()
        funding = "PAID" if kind in ("SUBSCRIPTION", "PURCHASED") else "PROMOTIONAL"
        args = dict(
            id=allocation,
            org=org,
            wallet=wallet,
            kind=kind,
            funding=funding,
            units=amount,
            seconds=seconds,
            source=str(allocation),
        )
        conn.execute(
            text("""INSERT INTO commerce.credit_allocations
            (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,issued_at,expires_at,source_key)
            VALUES (:id,:org,:wallet,:kind,:kind,:funding,:units,clock_timestamp()-interval '1 day',
            CASE WHEN :seconds=0 THEN NULL
                 ELSE clock_timestamp()+:seconds*interval '1 second' END,:source)"""),
            args,
        )
        conn.execute(
            text("""INSERT INTO commerce.credit_balances
            (org_id,allocation_id,available_units,reserved_units,used_units,frozen_units,expired_units,revoked_units)
            VALUES (:org,:id,:units,0,0,0,0,0)"""),
            args,
        )
        conn.execute(
            text("""INSERT INTO commerce.credit_ledger_entries
            (id,org_id,allocation_id,operation_id,movement_no,kind,from_bucket,to_bucket,units,reason,occurred_at)
            VALUES (:entry,:org,:id,:op,0,'GRANT','SOURCE','AVAILABLE',:units,
                    'FIXTURE',clock_timestamp())"""),
            {**args, "entry": uuid7(), "op": uuid7()},
        )
        lots.append(allocation)

    def make_job(units, funding="PAID", independent=False):
        quote, job = uuid7(), uuid7()
        params = dict(
            q=quote,
            j=job,
            org=org,
            user=user,
            v=version,
            w=workflow,
            p=pv,
            funding=funding,
            units=units,
            independent=independent,
        )
        conn.execute(
            text("""INSERT INTO jobs.generation_quotes
            (id,org_id,requester_id,model_version_id,workflow_id,pricing_version_id,funding_class,
            generation_type,output_count,max_units,spec,entitlement_snapshot,retention_snapshot,
            estimated_storage_bytes,independent_outputs,expires_at,created_at)
            VALUES (:q,:org,:user,:v,:w,:p,:funding,'TEXT_TO_IMAGE',1,:units,'{}','{}','{}',0,
                    :independent,clock_timestamp()+interval '5 minutes',clock_timestamp())"""),
            params,
        )
        conn.execute(
            text("""INSERT INTO jobs.generation_jobs
            (id,org_id,quote_id,requester_id,status,deadline,accepted_at)
            VALUES (:j,:org,:q,:user,'QUEUED',clock_timestamp()+interval '1 hour',
                    clock_timestamp())"""),
            params,
        )
        return job

    return org, lots, make_job


def test_phase7_ledger_reservation_expiry_and_restoration(database):
    from axora_api.commerce.ledger import (
        LedgerConflict,
        expire_available,
        reserve_for_job,
        settle_job,
    )

    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, lots, make_job = _ledger_fixture(
                conn,
                [
                    ("PURCHASED", 3000, 0),
                    ("SUBSCRIPTION", 1500, 5),
                    ("FREE", 2000, 300),
                    ("PROMOTIONAL", 400, 5),
                ],
            )
            job = make_job(2000)
            first = reserve_for_job(conn, org, job)
            assert reserve_for_job(conn, org, job) == first
            rows = conn.execute(
                text("""SELECT allocation_id,units FROM commerce.credit_reservation_items
                WHERE reservation_id=:r ORDER BY priority_no"""),
                dict(r=first.id),
            ).all()
            assert rows == [(lots[1], 1500), (lots[0], 500)]
            # No promotional top-up of paid funds; unapproved promo lots fail closed.
            with pytest.raises(LedgerConflict):
                reserve_for_job(conn, org, make_job(3000))
            promo_job = make_job(500, "PROMOTIONAL")
            with pytest.raises(LedgerConflict):
                reserve_for_job(conn, org, promo_job)
            assert (
                reserve_for_job(
                    conn, org, promo_job, compatible_promotional_lots=frozenset([lots[2]])
                ).units
                == 500
            )
            with pytest.raises(LedgerConflict):
                settle_job(conn, org, job, "FAILED", 0)
            conn.execute(text("SELECT pg_sleep(5.1)"))
            assert expire_available(conn, org) == 400  # reserved subscription remains protected
            assert expire_available(conn, org) == 0
            conn.execute(
                text("UPDATE jobs.generation_jobs SET status='FINALIZING' WHERE id=:j"), dict(j=job)
            )
            settled = settle_job(conn, org, job, "FAILED", 0)
            assert settled.status == "RESTORED"
            assert settle_job(conn, org, job, "FAILED", 0) == settled
            with pytest.raises(LedgerConflict):
                settle_job(conn, org, job, "CANCELLED", 0)
            restored = conn.execute(
                text("""SELECT a.original_kind,a.funding_class,a.granted_units,
                a.expires_at-a.issued_at AS lifetime,b.available_units
                FROM commerce.credit_allocations a JOIN commerce.credit_balances b
                  ON a.id=b.allocation_id
                WHERE a.org_id=:org AND a.source_allocation_id=:source"""),
                dict(org=org, source=lots[1]),
            ).one()
            from datetime import timedelta

            assert tuple(restored) == ("SUBSCRIPTION", "PAID", 1500, timedelta(days=7), 1500)
            assert (
                conn.execute(
                    text("""SELECT available_units FROM commerce.credit_balances
                WHERE allocation_id=:id"""),
                    dict(id=lots[0]),
                ).scalar_one()
                == 3000
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM commerce.credit_restorations WHERE job_id=:j"),
                    dict(j=job),
                ).scalar_one()
                == 1
            )
            partial = make_job(1000, independent=True)
            reserve_for_job(conn, org, partial)
            conn.execute(
                text("UPDATE jobs.generation_jobs SET status='FINALIZING' WHERE id=:j"),
                dict(j=partial),
            )
            assert settle_job(conn, org, partial, "PARTIAL", 400).charged == 400
            assert settle_job(conn, org, partial, "PARTIAL", 400).charged == 400
            # The immutable journal reconstructs each bucket after reserve and restoration.
            assert (
                conn.execute(
                    text("""SELECT count(*) FROM commerce.credit_balances b
                JOIN commerce.credit_allocations a ON a.id=b.allocation_id
                CROSS JOIN LATERAL (VALUES ('AVAILABLE',b.available_units),
                   ('RESERVED',b.reserved_units),
                   ('USED',b.used_units),('EXPIRED',b.expired_units),('FROZEN',b.frozen_units),
                   ('REVOKED',b.revoked_units)) x(bucket,units)
                WHERE b.org_id=:org AND x.units <> (SELECT COALESCE(sum(
                    CASE WHEN e.to_bucket=x.bucket THEN e.units ELSE 0 END -
                    CASE WHEN e.from_bucket=x.bucket THEN e.units ELSE 0 END),0)
                    FROM commerce.credit_ledger_entries e WHERE e.allocation_id=a.id)"""),
                    dict(org=org),
                ).scalar_one()
                == 0
            )
        finally:
            tx.rollback()


def test_phase7_ledger_concurrent_reservation_and_settlement(database):
    from axora_api.commerce.ledger import LedgerConflict, reserve_for_job, settle_job

    _, engine = database
    with engine.begin() as conn:
        org, lots, make_job = _ledger_fixture(conn, [("PURCHASED", 1000, 0)])
        jobs = [make_job(800), make_job(800)]
    barrier = Barrier(2)

    def attempt(job):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            try:
                reserve_for_job(conn, org, job)
                return job
            except LedgerConflict:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [j for j in pool.map(attempt, jobs) if j is not None]
    assert len(winners) == 1
    winner = winners[0]
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE jobs.generation_jobs SET status='FINALIZING' WHERE id=:id"),
            dict(id=winner),
        )
    barrier = Barrier(2)

    def finish(_):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            return settle_job(conn, org, winner, "SUCCESS", 800)

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(finish, range(2)))
    assert result[0] == result[1]
    with engine.begin() as conn:
        assert reserve_for_job(conn, org, winner) == result[0]
        assert conn.execute(
            text("""SELECT available_units,reserved_units,used_units
            FROM commerce.credit_balances WHERE allocation_id=:id"""),
            dict(id=lots[0]),
        ).one() == (200, 0, 800)
        assert (
            conn.execute(
                text("""SELECT count(*) FROM commerce.credit_ledger_entries
            WHERE job_id=:job AND kind='SETTLE'"""),
                dict(job=winner),
            ).scalar_one()
            == 1
        )
        with pytest.raises(LedgerConflict):
            settle_job(conn, org, winner, "CANCELLED", 800)


def test_phase7_verified_purchase_and_credit_pages(database):
    from axora_api.commerce.ledger import LedgerConflict, issue_purchased_credits

    url, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, _ = _ledger_fixture(conn, [])
            user = conn.execute(
                text("SELECT owner_user_id FROM iam.organizations WHERE id=:org"), dict(org=org)
            ).scalar_one()
            other_user, other = _insert_project_owner(conn)
            billing, provider, order, attempt, payment = [uuid7() for _ in range(5)]
            conn.execute(
                text("""INSERT INTO commerce.billing_accounts(id,org_id,region,currency)
                VALUES (:id,:org,'IN','INR')"""),
                dict(id=billing, org=org),
            )
            conn.execute(
                text("""INSERT INTO commerce.payment_providers(id,code,enabled)
                VALUES (:id,:code,false)"""),
                dict(id=provider, code=str(provider)),
            )
            conn.execute(
                text("""INSERT INTO commerce.purchase_orders
                (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,
                 expires_at) VALUES (:id,:org,:billing,'CUSTOM_CREDITS','PENDING',100,'INR',
                 CAST(:snapshot AS jsonb),now()+interval '1 hour')"""),
                dict(
                    id=order, org=org, billing=billing, snapshot=json.dumps({"credit_units": 1250})
                ),
            )
            with pytest.raises(LedgerConflict):
                issue_purchased_credits(conn, org, order)
            conn.execute(
                text("""INSERT INTO commerce.payment_attempts
                (id,org_id,order_id,provider_id,status)
                VALUES (:id,:org,:order,:provider,'SUCCEEDED')
                """),
                dict(id=attempt, org=org, order=order, provider=provider),
            )
            conn.execute(
                text("""INSERT INTO commerce.payment_transactions
                (id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,
                 amount_minor,currency,verified_at)
                VALUES (:id,:org,:order,:attempt,:provider,:ref,100,'INR',now())"""),
                dict(
                    id=payment,
                    org=org,
                    order=order,
                    attempt=attempt,
                    provider=provider,
                    ref=str(payment),
                ),
            )
            conn.execute(
                text("""INSERT INTO commerce.order_fulfillments
                (org_id,order_id,payment_id,fulfilled_at,amount_minor,currency)
                VALUES (:org,:order,:payment,now(),100,'INR')"""),
                dict(org=org, order=order, payment=payment),
            )
            conn.execute(
                text("""UPDATE commerce.purchase_orders
                SET status='FULFILLED',fulfilled_at=now() WHERE id=:id"""),
                dict(id=order),
            )
            allocation = issue_purchased_credits(conn, org, order)
            assert issue_purchased_credits(conn, org, order) == allocation
            with pytest.raises(LedgerConflict):
                issue_purchased_credits(conn, other, order)

            def test_session():
                conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
                try:
                    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                        yield session
                finally:
                    conn.execute(text("RESET ROLE"))

            app = create_app(Settings(database_url=SecretStr(url)))
            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}/credits"
            with TestClient(app) as client:
                reply = client.get(prefix + "/allocations?limit=1")
                assert reply.status_code == 200, reply.text
                validate_schema("AllocationPage", reply.json())
                assert reply.headers["Cache-Control"] == "no-store"
                assert reply.json()["items"][0]["id"] == str(allocation)
                assert reply.json()["items"][0]["available_units"] == 1250
                assert reply.json()["items"][0]["expires_at"] is None
                assert reply.json()["next_cursor"] is None
                history = client.get(prefix + "/history")
                assert history.status_code == 200, history.text
                validate_schema("CreditMovementPage", history.json())
                assert [(x["kind"], x["units"]) for x in history.json()["items"]] == [
                    ("PURCHASE", 1250)
                ]
                assert client.get(prefix + "/history?cursor=bad").status_code == 422
                assert client.get(prefix + "/history?limit=101").status_code == 422
                assert (
                    client.get(
                        prefix + f"/history?cursor={history.json()['items'][0]['id']}"
                    ).json()["items"]
                    == []
                )
                assert client.get(prefix + "/balance").json()["paid_available_units"] == 1250
                app.dependency_overrides[require_principal] = lambda: Principal(other_user)
                assert client.get(prefix + "/allocations").status_code == 404
                assert client.get(prefix + "/history").status_code == 404
        finally:
            tx.rollback()


def test_phase7_paid_activation_and_versioned_catalogs(database):
    from axora_api.commerce.ledger import LedgerConflict
    from axora_api.commerce.subscription_service import (
        activate_initial_paid_period,
        issue_current_subscription_cycle,
    )

    url, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, _ = _ledger_fixture(conn, [])
            user = conn.execute(
                text("SELECT owner_user_id FROM iam.organizations WHERE id=:org"), dict(org=org)
            ).scalar_one()
            other_user, other = _insert_project_owner(conn)
            billing, provider, order, attempt, payment, plan, version, price, pack, packver = [
                uuid7() for _ in range(10)
            ]
            conn.execute(
                text("""INSERT INTO commerce.billing_accounts(id,org_id,region,currency)
                VALUES (:id,:org,'IN','INR')"""),
                dict(id=billing, org=org),
            )
            conn.execute(
                text("""INSERT INTO assets.storage_usage
                (org_id,used_bytes,reserved_bytes,quota_bytes)
                VALUES (:org,0,0,100)"""),
                dict(org=org),
            )
            conn.execute(
                text("""INSERT INTO commerce.subscription_plans(id,code,name)
                VALUES (:id,:code,'Fixture Paid')"""),
                dict(id=plan, code=str(plan)),
            )
            entitlements = {
                "model_version_ids": [],
                "generator_types": ["TEXT_TO_IMAGE"],
                "max_concurrent_jobs": 1,
                "max_paid_outputs": 2,
                "storage_quota_bytes": 10000,
                "media_retention_seconds": 86400,
                "queue_weight": 1,
                "max_resolution_pixels": 1000000,
                "max_video_duration_ms": 1000,
            }

            def publish_version(vid, pid, number, units, amount, future):
                conn.execute(
                    text("""INSERT INTO commerce.plan_versions
                    (id,plan_id,version,display_name,entitlements,allocation_frequency,allocation_units)
                    VALUES (:id,:plan,:n,'Fixture Paid',CAST(:e AS jsonb),'MONTHLY',:units)"""),
                    dict(id=vid, plan=plan, n=number, e=json.dumps(entitlements), units=units),
                )
                conn.execute(
                    text("""INSERT INTO commerce.plan_prices
                    (id,plan_version_id,region,currency,billing_interval,amount_minor,tax_inclusive)
                    VALUES (:id,:v,'IN','INR','ANNUAL',:amount,true)"""),
                    dict(id=pid, v=vid, amount=amount),
                )
                conn.execute(
                    text("""UPDATE commerce.plan_versions SET status='PUBLISHED',
                    published_at=now()-interval '1 day',
                    effective_at=CASE WHEN :future THEN now()+interval '1 day' ELSE now() END
                    WHERE id=:id"""),
                    dict(id=vid, future=future),
                )

            publish_version(version, price, 1, 1000, 12000, False)
            future_version, future_price = uuid7(), uuid7()
            publish_version(future_version, future_price, 2, 2000, 24000, True)
            conn.execute(
                text("INSERT INTO commerce.credit_packs(id,code) VALUES (:id,:code)"),
                dict(id=pack, code=str(pack)),
            )
            conn.execute(
                text("""INSERT INTO commerce.credit_pack_versions
                (id,pack_id,version,credit_units,amount_minor,currency,region)
                VALUES (:id,:pack,1,2000,200,'INR','IN')"""),
                dict(id=packver, pack=pack),
            )
            conn.execute(
                text("""UPDATE commerce.credit_pack_versions SET status='PUBLISHED',
                published_at=now(),effective_at=now() WHERE id=:id"""),
                dict(id=packver),
            )
            conn.execute(
                text("""INSERT INTO commerce.credit_pack_versions
                (id,pack_id,version,credit_units,amount_minor,currency,region)
                VALUES (:id,:pack,2,3000,300,'USD','US')"""),
                dict(id=uuid7(), pack=pack),
            )
            conn.execute(
                text("""INSERT INTO commerce.payment_providers(id,code,enabled)
                VALUES (:id,:code,false)"""),
                dict(id=provider, code=str(provider)),
            )
            conn.execute(
                text("""INSERT INTO commerce.purchase_orders
                (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
                VALUES (:id,:org,:billing,'SUBSCRIPTION','PENDING',12000,'INR',
                        CAST(:snapshot AS jsonb),now()+interval '1 hour')"""),
                dict(
                    id=order,
                    org=org,
                    billing=billing,
                    snapshot=json.dumps({"plan_version_id": str(version), "price_id": str(price)}),
                ),
            )
            with pytest.raises(LedgerConflict):
                activate_initial_paid_period(conn, org, order)
            conn.execute(
                text("""INSERT INTO commerce.payment_attempts
                (id,org_id,order_id,provider_id,status)
                VALUES (:id,:org,:order,:provider,'SUCCEEDED')"""),
                dict(id=attempt, org=org, order=order, provider=provider),
            )
            conn.execute(
                text("""INSERT INTO commerce.payment_transactions
                (id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,
                 amount_minor,currency,verified_at)
                VALUES (:id,:org,:order,:attempt,:provider,:ref,12000,'INR',now())"""),
                dict(
                    id=payment,
                    org=org,
                    order=order,
                    attempt=attempt,
                    provider=provider,
                    ref=str(payment),
                ),
            )
            conn.execute(
                text("""INSERT INTO commerce.order_fulfillments
                (org_id,order_id,payment_id,fulfilled_at,amount_minor,currency)
                VALUES (:org,:order,:payment,now(),12000,'INR')"""),
                dict(org=org, order=order, payment=payment),
            )
            conn.execute(
                text("""UPDATE commerce.purchase_orders
                SET status='FULFILLED',fulfilled_at=now() WHERE id=:id"""),
                dict(id=order),
            )
            sub = activate_initial_paid_period(conn, org, order)
            assert activate_initial_paid_period(conn, org, order) == sub
            assert (
                conn.execute(
                    text("""SELECT count(*) FROM commerce.allocation_cycles
                WHERE period_id=:id"""),
                    dict(id=order),
                ).scalar_one()
                == 12
            )
            allocation = issue_current_subscription_cycle(conn, org, order)
            assert allocation is not None
            assert issue_current_subscription_cycle(conn, org, order) == allocation
            assert (
                conn.execute(
                    text("""SELECT count(*) FROM commerce.allocation_cycles
                WHERE period_id=:id AND issued_at IS NOT NULL"""),
                    dict(id=order),
                ).scalar_one()
                == 1
            )
            assert (
                conn.execute(
                    text("""SELECT quota_bytes FROM assets.storage_usage
                WHERE org_id=:org"""),
                    dict(org=org),
                ).scalar_one()
                == 10000
            )

            def test_session():
                conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
                try:
                    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                        yield session
                finally:
                    conn.execute(text("RESET ROLE"))

            app = create_app(Settings(database_url=SecretStr(url)))
            app.dependency_overrides[get_session] = test_session
            app.dependency_overrides[require_principal] = lambda: Principal(user)
            prefix = f"/api/v1/organizations/{org}"
            with TestClient(app) as client:
                plans = client.get(prefix + "/plans")
                assert plans.status_code == 200, plans.text
                validate_schema("PlanPage", plans.json())
                item = next(x for x in plans.json()["items"] if x["id"] == str(plan))
                assert item["version_id"] == str(version)
                assert item["prices"] == [
                    {
                        "id": str(price),
                        "amount_minor": 12000,
                        "currency": "INR",
                        "interval": "ANNUAL",
                    }
                ]
                packs = client.get(prefix + "/credit-packs")
                assert packs.status_code == 200, packs.text
                validate_schema("CreditPackPage", packs.json())
                assert (
                    next(x for x in packs.json()["items"] if x["id"] == str(pack))["units"] == 2000
                )
                current = client.get(prefix + "/subscriptions/current")
                assert current.status_code == 200, current.text
                validate_schema("Subscription", current.json())
                assert current.json()["plan_version_id"] == str(version)
                assert current.json()["auto_renew"] is False
                assert (
                    client.get(prefix + "/credits/balance").json()["subscription_available_units"]
                    == 1000
                )
                assert client.get(prefix + "/plans?cursor=invalid").status_code == 422
                app.dependency_overrides[require_principal] = lambda: Principal(other_user)
                assert client.get(prefix + "/plans").status_code == 404
                assert client.get(prefix + "/credit-packs").status_code == 404
                assert client.get(prefix + "/subscriptions/current").status_code == 404
                assert (
                    client.get(f"/api/v1/organizations/{other}/subscriptions/current").status_code
                    == 404
                )
        finally:
            tx.rollback()


def test_phase7_renewal_scheduled_changes_and_expiry(database, monkeypatch):
    from datetime import timedelta
    from uuid import UUID

    from fastapi import Response

    from axora_api.catalog.routes import effective_entitlements
    from axora_api.commerce import subscription_service
    from axora_api.commerce.cycles import anchored_boundary
    from axora_api.commerce.ledger import LedgerConflict
    from axora_api.commerce.subscription_lifecycle import (
        _latest,
        confirm_scheduled_change,
        expire_paid_subscription,
        quote_change,
        renew_paid_period,
        schedule_cancel,
    )
    from axora_api.commerce.subscription_service import issue_current_subscription_cycle
    from axora_api.commerce.subscriptions import get_subscription
    from axora_api.commerce.upgrade_orders import (
        activate_verified_upgrade,
        prepare_upgrade_order,
        require_verified_upgrade_order,
    )

    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
            anchor = now - timedelta(days=35)
            boundary = anchored_boundary(anchor, "MONTHLY", 1)
            end = anchored_boundary(anchor, "MONTHLY", 2)
            assert boundary < now < end
            entitlements = {
                "model_version_ids": [],
                "generator_types": ["TEXT_TO_IMAGE"],
                "max_concurrent_jobs": 1,
                "max_paid_outputs": 2,
                "storage_quota_bytes": 10000,
                "media_retention_seconds": 86400,
                "queue_weight": 1,
                "max_resolution_pixels": 1000000,
                "max_video_duration_ms": 1000,
            }
            paid, lower, higher, annual = uuid7(), uuid7(), uuid7(), uuid7()
            annual_high = uuid7()
            for plan in (paid, lower, higher, annual, annual_high):
                conn.execute(
                    text("""INSERT INTO commerce.subscription_plans(id,code,name)
                    VALUES (:id,:code,'Lifecycle fixture')"""),
                    dict(id=plan, code=str(plan)),
                )

            def version_for(plan, number, amount, units, quota, effective, interval="MONTHLY"):
                version, price = uuid7(), uuid7()
                e = {**entitlements, "storage_quota_bytes": quota}
                conn.execute(
                    text("""INSERT INTO commerce.plan_versions
                    (id,plan_id,version,display_name,entitlements,allocation_frequency,
                     allocation_units)
                    VALUES (:id,:plan,:n,'Lifecycle',CAST(:e AS jsonb),'MONTHLY',:units)"""),
                    dict(id=version, plan=plan, n=number, e=json.dumps(e), units=units),
                )
                conn.execute(
                    text("""INSERT INTO commerce.plan_prices
                    (id,plan_version_id,region,currency,billing_interval,amount_minor,tax_inclusive)
                    VALUES (:id,:v,'IN','INR',:interval,:amount,true)"""),
                    dict(id=price, v=version, amount=amount, interval=interval),
                )
                conn.execute(
                    text("""UPDATE commerce.plan_versions SET status='PUBLISHED',
                    published_at=:at,effective_at=:at WHERE id=:id"""),
                    dict(id=version, at=effective),
                )
                return version, price

            v1, p1 = version_for(paid, 1, 100, 1000, 10000, anchor)
            v2, p2 = version_for(paid, 2, 200, 2000, 10000, boundary)
            low, low_price = version_for(lower, 1, 50, 500, 1000, anchor)
            high, high_price = version_for(higher, 1, 400, 4000, 15000, anchor)
            year, year_price = version_for(annual, 1, 600, 500, 1000, anchor, "ANNUAL")

            high_year, high_year_price = version_for(
                annual_high, 1, 1200, 1000, 2000, anchor, "ANNUAL"
            )

            def historical_subscription(org):
                billing, sub, period = uuid7(), uuid7(), uuid7()
                conn.execute(
                    text("""INSERT INTO commerce.billing_accounts(id,org_id,region,currency)
                    VALUES (:id,:org,'IN','INR')"""),
                    dict(id=billing, org=org),
                )
                conn.execute(
                    text("""INSERT INTO assets.storage_usage
                    (org_id,used_bytes,reserved_bytes,quota_bytes)
                    VALUES (:org,5000,0,10000)"""),
                    dict(org=org),
                )
                conn.execute(
                    text("""INSERT INTO commerce.subscriptions
                    (id,org_id,billing_account_id,status,auto_renew,billing_anchor)
                    VALUES (:id,:org,:billing,'ACTIVE',true,:anchor)"""),
                    dict(id=sub, org=org, billing=billing, anchor=anchor),
                )
                conn.execute(
                    text("""INSERT INTO commerce.subscription_periods
                    (id,org_id,subscription_id,plan_version_id,price_id,starts_at,ends_at,
                     billing_interval,charge_minor,currency,entitlement_snapshot)
                    VALUES (:id,:org,:sub,:v,:p,:start,:end,'MONTHLY',100,'INR',
                            CAST(:e AS jsonb))"""),
                    dict(
                        id=period,
                        org=org,
                        sub=sub,
                        v=v1,
                        p=p1,
                        start=anchor,
                        end=boundary,
                        e=json.dumps(entitlements),
                    ),
                )
                return billing, sub, period

            org, _, _ = _ledger_fixture(conn, [])
            billing, sub, period = historical_subscription(org)
            provider, order, attempt, payment = [uuid7() for _ in range(4)]
            conn.execute(
                text("""INSERT INTO commerce.payment_providers(id,code,enabled)
                VALUES (:id,:code,false)"""),
                dict(id=provider, code=str(provider)),
            )
            conn.execute(
                text("""INSERT INTO commerce.purchase_orders
                (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
                VALUES (:id,:org,:billing,'RENEWAL','PENDING',200,'INR',CAST(:snapshot AS jsonb),
                        now()+interval '1 hour')"""),
                dict(
                    id=order,
                    org=org,
                    billing=billing,
                    snapshot=json.dumps(
                        {
                            "prior_period_id": str(period),
                            "plan_version_id": str(v2),
                            "price_id": str(p2),
                        }
                    ),
                ),
            )
            with pytest.raises(LedgerConflict):
                renew_paid_period(conn, org, order)
            conn.execute(
                text("""INSERT INTO commerce.payment_attempts
                (id,org_id,order_id,provider_id,status)
                VALUES (:id,:org,:order,:provider,'SUCCEEDED')"""),
                dict(id=attempt, org=org, order=order, provider=provider),
            )
            conn.execute(
                text("""INSERT INTO commerce.payment_transactions
                (id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,
                 amount_minor,currency,verified_at)
                VALUES (:id,:org,:order,:attempt,:provider,:ref,200,'INR',now())"""),
                dict(
                    id=payment,
                    org=org,
                    order=order,
                    attempt=attempt,
                    provider=provider,
                    ref=str(payment),
                ),
            )
            conn.execute(
                text("""INSERT INTO commerce.order_fulfillments
                (org_id,order_id,payment_id,fulfilled_at,amount_minor,currency)
                VALUES (:org,:order,:payment,now(),200,'INR')"""),
                dict(org=org, order=order, payment=payment),
            )
            conn.execute(
                text("""UPDATE commerce.purchase_orders SET status='FULFILLED',
                fulfilled_at=now() WHERE id=:id"""),
                dict(id=order),
            )
            assert renew_paid_period(conn, org, order) == sub
            assert renew_paid_period(conn, org, order) == sub
            assert conn.execute(
                text("""SELECT starts_at,ends_at,charge_minor,plan_version_id
                FROM commerce.subscription_periods WHERE id=:id"""),
                dict(id=order),
            ).one() == (boundary, end, 200, v2)
            allocation = issue_current_subscription_cycle(conn, org, order)
            assert allocation == issue_current_subscription_cycle(conn, org, order)
            assert (
                conn.execute(
                    text("""SELECT granted_units FROM commerce.credit_allocations
                WHERE id=:id"""),
                    dict(id=allocation),
                ).scalar_one()
                == 2000
            )

            def fulfill_upgrade(org, upgrade_order, total):
                u_attempt, u_payment = uuid7(), uuid7()
                conn.execute(
                    text("""INSERT INTO commerce.payment_attempts
                    (id,org_id,order_id,provider_id,status)
                    VALUES (:id,:org,:order,:provider,'SUCCEEDED')"""),
                    dict(id=u_attempt, org=org, order=upgrade_order, provider=provider),
                )
                conn.execute(
                    text("""INSERT INTO commerce.payment_transactions
                    (id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,
                     amount_minor,currency,verified_at)
                    VALUES (:id,:org,:order,:attempt,:provider,:ref,:total,
                            'INR',clock_timestamp())"""),
                    dict(
                        id=u_payment,
                        org=org,
                        order=upgrade_order,
                        attempt=u_attempt,
                        provider=provider,
                        ref=str(u_payment),
                        total=total,
                    ),
                )
                conn.execute(
                    text("""INSERT INTO commerce.order_fulfillments
                    (org_id,order_id,payment_id,fulfilled_at,amount_minor,currency)
                    VALUES (:org,:order,:payment,clock_timestamp(),:total,'INR')"""),
                    dict(org=org, order=upgrade_order, payment=u_payment, total=total),
                )
                conn.execute(
                    text("""UPDATE commerce.purchase_orders SET status='FULFILLED',
                    fulfilled_at=clock_timestamp() WHERE id=:id"""),
                    dict(id=upgrade_order),
                )
                return u_payment

            # Isolated checkout binding: no provider call, entitlement or credit grant.
            binding = conn.begin_nested()
            try:
                up = quote_change(conn, org, high, high_price, "UPGRADE")
                up_quote = UUID(str(up["id"]))
                with pytest.raises(LedgerConflict, match="Invalid or zero-charge"):
                    prepare_upgrade_order(conn, org, up_quote, tax_minor=-1)
                upgrade_order = prepare_upgrade_order(conn, org, up_quote, tax_minor=10)
                assert upgrade_order == prepare_upgrade_order(conn, org, up_quote, tax_minor=10)
                with pytest.raises(LedgerConflict, match="Conflicting upgrade order replay"):
                    prepare_upgrade_order(conn, org, up_quote, tax_minor=11)
                competing = UUID(str(quote_change(conn, org, high, high_price, "UPGRADE")["id"]))
                with pytest.raises(LedgerConflict, match="Existing subscription change"):
                    prepare_upgrade_order(conn, org, competing, tax_minor=10)
                other, _, _ = _ledger_fixture(conn, [])
                with pytest.raises(LedgerConflict):
                    prepare_upgrade_order(conn, other, up_quote, tax_minor=10)
                with pytest.raises(LedgerConflict):
                    require_verified_upgrade_order(conn, other, upgrade_order)
                with pytest.raises(LedgerConflict, match="Verified subscription fulfillment"):
                    require_verified_upgrade_order(conn, org, upgrade_order)
                with pytest.raises(LedgerConflict, match="Verified subscription fulfillment"):
                    activate_verified_upgrade(conn, org, upgrade_order)
                assert conn.execute(
                    text("""SELECT status,amount_minor FROM commerce.purchase_orders
                    WHERE id=:id"""),
                    dict(id=upgrade_order),
                ).one() == ("PENDING", int(up["amount_minor"]) + 10)
                u_payment = fulfill_upgrade(org, upgrade_order, int(up["amount_minor"]) + 10)
                assert require_verified_upgrade_order(conn, org, upgrade_order) == up_quote
                assert require_verified_upgrade_order(conn, org, upgrade_order) == up_quote
                assert (
                    conn.execute(
                        text("""SELECT count(*) FROM commerce.credit_allocations
                    WHERE org_id=:org AND payment_id=:payment"""),
                        dict(org=org, payment=u_payment),
                    ).scalar_one()
                    == 0
                )
                assert (
                    conn.execute(
                        text("""SELECT plan_version_id FROM commerce.subscription_periods
                    WHERE id=:id"""),
                        dict(id=order),
                    ).scalar_one()
                    == v2
                )
                with pytest.raises(LedgerConflict):
                    activate_verified_upgrade(conn, other, upgrade_order)
                activation = conn.begin_nested()
                try:
                    assert activate_verified_upgrade(conn, org, upgrade_order) == up_quote
                    assert activate_verified_upgrade(conn, org, upgrade_order) == up_quote
                    assert issue_current_subscription_cycle(conn, org, order) == allocation
                    assert _latest(conn, org)["plan_version_id"] == high
                    assert conn.execute(
                        text("""SELECT plan_version_id,price_id,starts_at,ends_at
                        FROM commerce.subscription_periods WHERE id=:id"""),
                        dict(id=order),
                    ).one() == (v2, p2, boundary, end)
                    assert conn.execute(
                        text("""SELECT granted_units,expires_at,funding_class
                        FROM commerce.credit_allocations
                        WHERE org_id=:org AND payment_id=:payment"""),
                        dict(org=org, payment=u_payment),
                    ).one() == (up["extra_credit_units"], end, "PAID")
                    assert (
                        conn.execute(
                            text("SELECT quota_bytes FROM assets.storage_usage WHERE org_id=:org"),
                            dict(org=org),
                        ).scalar_one()
                        == 15000
                    )
                    assert conn.execute(
                        text("""SELECT billing_anchor,auto_renew FROM commerce.subscriptions
                        WHERE id=:id"""),
                        dict(id=sub),
                    ).one() == (anchor, False)
                    actor = conn.execute(
                        text("SELECT owner_user_id FROM iam.organizations WHERE id=:org"),
                        dict(org=org),
                    ).scalar_one()
                    conn.execute(text("SET LOCAL ROLE axora_api_runtime"))
                    try:
                        with Session(
                            bind=conn, join_transaction_mode="create_savepoint"
                        ) as session:
                            assert (
                                get_subscription(
                                    str(org), Principal(actor), session, Response()
                                ).plan_version_id
                                == high
                            )
                            assert (
                                effective_entitlements(session, org, actor).storage_quota_bytes
                                == 15000
                            )
                    finally:
                        conn.execute(text("RESET ROLE"))
                finally:
                    activation.rollback()
                schedule_cancel(conn, org)
                with pytest.raises(LedgerConflict, match="Existing subscription change"):
                    require_verified_upgrade_order(conn, org, upgrade_order)
            finally:
                binding.rollback()

            quote = quote_change(conn, org, low, low_price, "DOWNGRADE")
            qid = UUID(str(quote["id"]))
            assert quote["storage_eligible"] is False and quote["excess_bytes"] == 4000
            with pytest.raises(LedgerConflict, match="STORAGE_QUOTA_EXCEEDED"):
                confirm_scheduled_change(conn, org, qid)
            conn.execute(
                text("UPDATE assets.storage_usage SET used_bytes=500 WHERE org_id=:org"),
                dict(org=org),
            )
            assert confirm_scheduled_change(conn, org, qid) == qid
            assert confirm_scheduled_change(conn, org, qid) == qid
            upgrade = quote_change(conn, org, high, high_price, "UPGRADE")
            assert 0 < int(upgrade["amount_minor"]) <= 200
            assert 0 < int(upgrade["extra_credit_units"]) <= 2000
            conn.execute(
                text("UPDATE assets.storage_usage SET used_bytes=20000 WHERE org_id=:org"),
                dict(org=org),
            )
            cancel = schedule_cancel(conn, org)
            assert schedule_cancel(conn, org) == cancel
            assert not expire_paid_subscription(conn, org)
            assert (
                conn.execute(
                    text("SELECT status FROM commerce.subscription_changes WHERE id=:id"),
                    dict(id=qid),
                ).scalar_one()
                == "CANCELLED"
            )
            assert (
                conn.execute(
                    text("SELECT auto_renew FROM commerce.subscriptions WHERE id=:id"), dict(id=sub)
                ).scalar_one()
                is False
            )

            # A verified scheduled interval change must still recheck storage at activation.
            changed, _, _ = _ledger_fixture(conn, [])
            cbilling, csub, cperiod = historical_subscription(changed)
            change, corder, cattempt, cpayment = [uuid7() for _ in range(4)]
            conn.execute(
                text("""
                INSERT INTO commerce.subscription_changes
                (id,org_id,subscription_id,target_plan_version_id,kind,status,effective_at,
                 quote_snapshot)
                VALUES (:id,:org,:sub,:target,'INTERVAL_CHANGE','SCHEDULED',:at,
                        CAST(:snapshot AS jsonb))
                """),
                dict(
                    id=change,
                    org=changed,
                    sub=csub,
                    target=year,
                    at=boundary,
                    snapshot=json.dumps({"price_id": str(year_price), "lower_paid": True}),
                ),
            )
            conn.execute(
                text("""
                INSERT INTO commerce.purchase_orders
                (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
                VALUES (:id,:org,:billing,'RENEWAL','FULFILLED',600,'INR',
                        CAST(:snapshot AS jsonb),now()+interval '1 hour')
                """),
                dict(
                    id=corder,
                    org=changed,
                    billing=cbilling,
                    snapshot=json.dumps(
                        {
                            "prior_period_id": str(cperiod),
                            "plan_version_id": str(year),
                            "price_id": str(year_price),
                        }
                    ),
                ),
            )
            conn.execute(
                text("""
                INSERT INTO commerce.payment_attempts
                (id,org_id,order_id,provider_id,status)
                VALUES (:id,:org,:order,:provider,'SUCCEEDED')
                """),
                dict(id=cattempt, org=changed, order=corder, provider=provider),
            )
            conn.execute(
                text("""
                INSERT INTO commerce.payment_transactions
                (id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,amount_minor,
                 currency,verified_at)
                VALUES (:id,:org,:order,:attempt,:provider,:ref,600,'INR',now())
                """),
                dict(
                    id=cpayment,
                    org=changed,
                    order=corder,
                    attempt=cattempt,
                    provider=provider,
                    ref=str(cpayment),
                ),
            )
            conn.execute(
                text("""
                INSERT INTO commerce.order_fulfillments
                (org_id,order_id,payment_id,fulfilled_at,amount_minor,currency)
                VALUES (:org,:order,:payment,now(),600,'INR')
                """),
                dict(org=changed, order=corder, payment=cpayment),
            )
            with pytest.raises(LedgerConflict, match="STORAGE_QUOTA_EXCEEDED"):
                renew_paid_period(conn, changed, corder)
            assert (
                conn.execute(
                    text("SELECT count(*) FROM commerce.subscription_periods WHERE id=:id"),
                    dict(id=corder),
                ).scalar_one()
                == 0
            )
            conn.execute(
                text("UPDATE assets.storage_usage SET used_bytes=500 WHERE org_id=:org"),
                dict(org=changed),
            )
            assert renew_paid_period(conn, changed, corder) == csub
            assert conn.execute(
                text("""
                SELECT ends_at,billing_interval FROM commerce.subscription_periods WHERE id=:id
                """),
                dict(id=corder),
            ).one() == (anchored_boundary(anchor, "MONTHLY", 13), "ANNUAL")
            assert (
                conn.execute(
                    text("""
                SELECT count(*) FROM commerce.allocation_cycles WHERE period_id=:id
                """),
                    dict(id=corder),
                ).scalar_one()
                == 12
            )
            assert (
                conn.execute(
                    text("SELECT status FROM commerce.subscription_changes WHERE id=:id"),
                    dict(id=change),
                ).scalar_one()
                == "APPLIED"
            )

            # Annual upgrades preserve the base funding and grant only the active cycle.
            base = issue_current_subscription_cycle(conn, changed, corder)
            aq = quote_change(conn, changed, high_year, high_year_price, "UPGRADE")
            aq_id = UUID(str(aq["id"]))
            ao = prepare_upgrade_order(conn, changed, aq_id, tax_minor=0)
            ap = fulfill_upgrade(changed, ao, int(aq["amount_minor"]))
            assert activate_verified_upgrade(conn, changed, ao) == aq_id
            assert issue_current_subscription_cycle(conn, changed, corder) == base
            assert (
                conn.execute(
                    text("""SELECT granted_units FROM commerce.credit_allocations
                WHERE org_id=:org AND payment_id=:payment"""),
                    dict(org=changed, payment=ap),
                ).scalar_one()
                == aq["extra_credit_units"]
            )
            later = anchored_boundary(anchor, "MONTHLY", 2) + timedelta(seconds=1)
            with monkeypatch.context() as patch:
                patch.setattr(subscription_service, "_now", lambda conn: later)
                next_base = issue_current_subscription_cycle(conn, changed, corder)
                assert next_base != base
                assert issue_current_subscription_cycle(conn, changed, corder) == next_base
            assert conn.execute(
                text("""SELECT granted_units FROM commerce.credit_allocations
                WHERE org_id=:org AND payment_id=:payment ORDER BY issued_at"""),
                dict(org=changed, payment=ap),
            ).scalars().all() == [aq["extra_credit_units"], 500]

            ended, lots, _ = _ledger_fixture(
                conn, [("PURCHASED", 800, 0), ("SUBSCRIPTION", 500, -5)]
            )
            _, old_sub, _ = historical_subscription(ended)
            schedule_cancel(conn, ended)
            assert expire_paid_subscription(conn, ended)
            assert not expire_paid_subscription(conn, ended)
            assert (
                conn.execute(
                    text("SELECT status FROM commerce.subscriptions WHERE id=:id"), dict(id=old_sub)
                ).scalar_one()
                == "CANCELLED"
            )
            assert conn.execute(
                text("""SELECT available_units,expired_units FROM commerce.credit_balances
                WHERE allocation_id=:id"""),
                dict(id=lots[0]),
            ).one() == (800, 0)
            assert conn.execute(
                text("""SELECT available_units,expired_units FROM commerce.credit_balances
                WHERE allocation_id=:id"""),
                dict(id=lots[1]),
            ).one() == (0, 500)
            assert (
                conn.execute(
                    text("SELECT used_bytes FROM assets.storage_usage WHERE org_id=:org"),
                    dict(org=ended),
                ).scalar_one()
                == 5000
            )
        finally:
            tx.rollback()
