"""Compose-only entrypoint. Fixed isolated local database, no production targets."""

import os
import re
import subprocess
import sys
from pathlib import Path

from psycopg import connect, sql

HOST = "db"
DB = "axora_local"
ADMIN = "axora_local_admin"
LOGIN = "axora_local_api"


def secret(name: str) -> str:
    value = (Path("/run/secrets") / name).read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{64}", value):
        raise RuntimeError("Invalid local secret; run prepare_local.py")
    return value


def migrate() -> None:
    password = secret("postgres_password")
    api_password = secret("api_password")
    env = {
        **os.environ,
        "AXORA_MIGRATION_DATABASE_URL": f"postgresql+psycopg://{ADMIN}:{password}@{HOST}:5432/{DB}",
    }
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
    with connect(host=HOST, dbname=DB, user=ADMIN, password=password, autocommit=True) as conn:
        for name in (
            "workspace_runtime_grants.sql",
            "media_read_runtime_grants.sql",
            "api_runtime_grants.sql",
            "registration_runtime_grants.sql",
            "session_runtime_grants.sql",
            "rbac_runtime_grants.sql",
        ):
            conn.execute((Path(__file__).parent / name).read_text(), prepare=False)
        # The grant scripts own their transactions; login setup is separate.
        with conn.transaction():
            role = conn.execute(
                "SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole "
                "OR rolreplication OR rolbypassrls) FROM pg_roles WHERE rolname=%s",
                (LOGIN,),
            ).fetchone()
            if role is None:
                conn.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT"
                    ).format(sql.Identifier(LOGIN))
                )
            elif not role[0]:
                raise RuntimeError("Unexpected local runtime login configuration")
            unexpected = conn.execute(
                "SELECT EXISTS(SELECT 1 FROM pg_auth_members m "
                "JOIN pg_roles r ON r.oid=m.member JOIN pg_roles p ON p.oid=m.roleid "
                "WHERE r.rolname=%s AND p.rolname<>'axora_api_runtime')",
                (LOGIN,),
            ).fetchone()
            if unexpected is None or unexpected[0]:
                raise RuntimeError("Unexpected local login memberships")
            conn.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(LOGIN), sql.Literal(api_password)
                )
            )
            conn.execute(sql.SQL("GRANT axora_api_runtime TO {}").format(sql.Identifier(LOGIN)))


def api() -> None:
    password = secret("api_password")
    os.environ["AXORA_DATABASE_URL"] = f"postgresql+psycopg://{LOGIN}:{password}@{HOST}:5432/{DB}"
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "axora_api.main:create_app",
            "--factory",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
            "--no-access-log",
        ],
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["migrate"]:
        try:
            migrate()
        except Exception:
            raise SystemExit(
                "Local migration or role setup failed; check isolated database."
            ) from None
    elif sys.argv[1:] == ["api"]:
        api()
    else:
        raise SystemExit("Expected migrate or api")
