import os

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

config = context.config


def run_migrations_online() -> None:
    # No runtime credential fallback: require an explicit migration credential.
    value = os.environ.get("AXORA_MIGRATION_DATABASE_URL")
    if not value:
        raise RuntimeError("AXORA_MIGRATION_DATABASE_URL is required")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg" or not url.database:
        raise RuntimeError("Migration requires a PostgreSQL Psycopg database URL")
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    try:
        with engine.connect() as connection:
            # Check and lock the target before any DDL, serializing concurrent upgrades.
            version = int(connection.exec_driver_sql("SHOW server_version_num").scalar_one())
            if not 170000 <= version < 180000:
                raise RuntimeError("Axora baseline requires PostgreSQL 17")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(42005417)")
            context.configure(
                connection=connection,
                target_metadata=None,
                transactional_ddl=True,
                version_table_schema="public",
            )
            with context.begin_transaction():
                context.run_migrations()
            connection.commit()
    finally:
        engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline SQL generation is not supported for the snapshot migration")
run_migrations_online()
