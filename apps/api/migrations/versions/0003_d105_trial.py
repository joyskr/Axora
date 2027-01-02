"""Add the internal D-105 trial budget and entitlement persistence.

No campaign configured and no runtime writer grants or public routes.
"""

from alembic import op

revision = "0003_d105_trial"
down_revision = "0002_d101_learning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE commerce.trial_months (
            month_start date PRIMARY KEY,
            currency char(3) NOT NULL,
            model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),
            cost_minor bigint NOT NULL CHECK(cost_minor>0),
            limit_minor bigint NOT NULL CHECK(limit_minor>=0),
            committed_minor bigint NOT NULL DEFAULT 0 CHECK(committed_minor>=0),
            spent_minor bigint NOT NULL DEFAULT 0 CHECK(spent_minor>=0),
            enabled boolean NOT NULL DEFAULT false,
            CHECK(EXTRACT(DAY FROM month_start)=1)
        )
    """)
    op.execute("""
        CREATE TABLE commerce.trial_activations (
            user_id uuid PRIMARY KEY REFERENCES iam.users(id),
            org_id uuid NOT NULL,
            activated_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL,
            consumed boolean NOT NULL DEFAULT false,
            UNIQUE(user_id,org_id),
            FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id),
            CHECK(expires_at=activated_at+interval '24 hours')
        )
    """)
    op.execute("""
        CREATE TABLE commerce.trial_reservations (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL,
            org_id uuid NOT NULL,
            request_key text NOT NULL CHECK(length(request_key) BETWEEN 8 AND 128),
            month_start date NOT NULL REFERENCES commerce.trial_months(month_start),
            model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),
            reserved_minor bigint NOT NULL CHECK(reserved_minor>0),
            actual_minor bigint CHECK(actual_minor>=0),
            status text NOT NULL CHECK(status IN ('RESERVED','SUBMITTED','SETTLED','RELEASED')),
            evidence_ref text UNIQUE,
            created_at timestamptz NOT NULL,
            UNIQUE(user_id,request_key),
            FOREIGN KEY(user_id,org_id) REFERENCES commerce.trial_activations(user_id,org_id),
            CHECK((status='SETTLED')=(actual_minor IS NOT NULL)),
            CHECK((status='SETTLED')=(evidence_ref IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX one_open_trial_reservation ON commerce.trial_reservations(user_id)
        WHERE status IN ('RESERVED','SUBMITTED')
    """)


def downgrade() -> None:
    raise RuntimeError("Destructive trial evidence downgrade is disabled")
