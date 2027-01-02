"""Add durable, tenant-bound coupon usage for locked catalog checkout orders."""

from alembic import op

revision = "0005_d105_coupons"
down_revision = "0004_d105_referrals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE commerce.coupon_redemptions (
            order_id uuid PRIMARY KEY,
            org_id uuid NOT NULL,
            user_id uuid NOT NULL,
            campaign_id uuid NOT NULL REFERENCES commerce.promotional_campaigns(id),
            catalog_minor bigint NOT NULL CHECK(catalog_minor>0),
            discount_minor bigint NOT NULL CHECK(discount_minor>0),
            payable_minor bigint NOT NULL CHECK(payable_minor>0),
            currency char(3) NOT NULL,
            status text NOT NULL CHECK(status IN ('RESERVED','REDEEMED','RELEASED')),
            reserved_at timestamptz NOT NULL,
            finalized_at timestamptz,
            payment_id uuid UNIQUE,
            FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id),
            FOREIGN KEY(org_id,order_id,payable_minor,currency)
                REFERENCES commerce.purchase_orders(org_id,id,amount_minor,currency),
            FOREIGN KEY(org_id,order_id,payment_id,payable_minor,currency)
                REFERENCES commerce.payment_transactions(org_id,order_id,id,amount_minor,currency),
            CHECK(discount_minor<catalog_minor),
            CHECK((status='REDEEMED')=(payment_id IS NOT NULL)),
            CHECK((status='RESERVED')=(finalized_at IS NULL))
        )
    """)
    op.execute("""
        CREATE INDEX coupon_campaign_usage
        ON commerce.coupon_redemptions(campaign_id,user_id)
        WHERE status IN ('RESERVED','REDEEMED')
    """)


def downgrade() -> None:
    raise RuntimeError("Destructive coupon evidence downgrade is disabled")
