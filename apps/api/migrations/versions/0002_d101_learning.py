"""Add the exact owner-approved D-101 learning schema; collection stays disabled."""

import hashlib
from pathlib import Path

from alembic import op

revision = "0002_d101_learning"
down_revision = "0001_phase2"
branch_labels = None
depends_on = None

EXPECTED_SHA256 = "23e1012da57aebdc4d9280b1099511066b83074e4dcfa9675004ad8d3b6418e9"


def upgrade() -> None:
    snapshot = Path(__file__).resolve().parents[1] / "sql" / "0002_d101_learning.sql"
    raw = snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED_SHA256:
        raise RuntimeError("D-101 migration snapshot checksum mismatch")
    header, rest = raw.decode("utf-8").split("\nBEGIN;\n", 1)
    body, suffix = rest.rsplit("\nCOMMIT;", 1)
    if suffix.strip() or not header.startswith("-- D-101 additive target DDL"):
        raise RuntimeError("Unexpected D-101 snapshot transaction wrapper")
    driver = op.get_bind().connection.driver_connection
    with driver.cursor() as cursor:
        cursor.execute(body, prepare=False)


def downgrade() -> None:
    raise RuntimeError("Destructive learning-data downgrade is disabled")
