"""Add internal unique referral attribution and verified-payment reward provenance."""

from alembic import op

revision = "0004_d105_referrals"
down_revision = "0003_d105_trial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE commerce.referral_attributions (
            id uuid PRIMARY KEY,
            campaign_id uuid NOT NULL REFERENCES commerce.promotional_campaigns(id),
            referrer_user_id uuid NOT NULL,
            referrer_org_id uuid NOT NULL,
            referred_user_id uuid NOT NULL UNIQUE,
            referred_org_id uuid NOT NULL,
            accepted_at timestamptz NOT NULL,
            payment_id uuid UNIQUE,
            referrer_grant_id uuid,
            referred_grant_id uuid,
            rewarded_at timestamptz,
            CHECK(referrer_user_id<>referred_user_id AND referrer_org_id<>referred_org_id),
            FOREIGN KEY(referrer_org_id,referrer_user_id)
                REFERENCES iam.organization_members(org_id,user_id),
            FOREIGN KEY(referred_org_id,referred_user_id)
                REFERENCES iam.organization_members(org_id,user_id),
            FOREIGN KEY(referred_org_id,payment_id)
                REFERENCES commerce.payment_transactions(org_id,id),
            FOREIGN KEY(referrer_org_id,referrer_grant_id)
                REFERENCES commerce.promotion_grants(org_id,id),
            FOREIGN KEY(referred_org_id,referred_grant_id)
                REFERENCES commerce.promotion_grants(org_id,id),
            CHECK((payment_id IS NULL AND referrer_grant_id IS NULL
                   AND referred_grant_id IS NULL AND rewarded_at IS NULL)
               OR (payment_id IS NOT NULL AND referrer_grant_id IS NOT NULL
                   AND referred_grant_id IS NOT NULL AND rewarded_at IS NOT NULL))
        )
    """)


def downgrade() -> None:
    raise RuntimeError("Destructive referral evidence downgrade is disabled")
