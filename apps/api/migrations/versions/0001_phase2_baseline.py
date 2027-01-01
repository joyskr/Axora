"""Apply the exact approved Phase 2 schema snapshot, in one Alembic transaction."""

import hashlib
from pathlib import Path

from alembic import op

revision = "0001_phase2"
down_revision = None
branch_labels = None
depends_on = None

EXPECTED_SHA256 = "1031693b863ee0d14447c74b3cf08d3acd4565115ec85ddd3093597436174029"


def upgrade() -> None:
    snapshot = Path(__file__).resolve().parents[1] / "sql" / "0001_phase2_baseline.sql"
    raw = snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED_SHA256:
        raise RuntimeError("Initial migration snapshot checksum mismatch")
    # Alembic owns the transaction, including the version marker. Only strip the
    # exact outer transaction wrapper; leave PL/pgSQL bodies and every constraint intact.
    header, rest = raw.decode("utf-8").split("\nBEGIN;\n", 1)
    body, suffix = rest.rsplit("\nCOMMIT;", 1)
    if suffix.strip() or not header.startswith("-- Axora Phase 2 approved design baseline"):
        raise RuntimeError("Unexpected snapshot transaction wrapper")
    # Psycopg simple query: pass no parameter mapping (the SQL contains PL/pgSQL
    # format percent placeholders). Use the existing Alembic transaction.
    driver = op.get_bind().connection.driver_connection
    with driver.cursor() as cursor:
        cursor.execute(body, prepare=False)


def downgrade() -> None:
    # Never silently destroy a customer schema. Restore an approved backup or
    # design an explicit forward corrective migration.
    raise RuntimeError("Destructive baseline downgrade is disabled")
