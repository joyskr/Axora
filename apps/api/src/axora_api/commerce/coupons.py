"""Internal D-105 coupon reservations, exact checkout and verified capture binding.

Campaign versions are reviewed by the trusted service; no public code resolver,
commercial discounts, gateway calls, runtime grants or automatic expiry scheduler.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, RowMapping, text

from .incentives import coupon_discount
from .ledger import LedgerConflict, _now, _wallet


def quote_coupon(
    conn: Connection,
    org: UUID,
    actor: UUID,
    campaign: UUID,
    kind: str,
    currency: str,
    catalog_minor: int,
    now: datetime,
    expires: datetime,
) -> int:
    """Return the campaign discount after locking its finite usage allowance."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    _wallet(conn, org)
    row = (
        conn.execute(
            text("""
                SELECT c.rules,c.ends_at FROM commerce.promotional_campaigns c
                JOIN iam.users u ON u.id=:user
                JOIN iam.organization_members m ON m.user_id=u.id AND m.org_id=:org
                WHERE c.id=:campaign AND c.status='PUBLISHED' AND c.enabled
                  AND c.starts_at<=:now AND c.effective_at<=:now
                  AND (c.ends_at IS NULL OR c.ends_at>=:expires)
                  AND u.status='ACTIVE' AND u.email_verified_at IS NOT NULL AND m.active
                  AND NOT EXISTS (
                    SELECT 1 FROM commerce.promotional_campaigns n
                    WHERE n.code=c.code AND n.status IN ('PUBLISHED','ARCHIVED')
                      AND n.effective_at<=:now
                      AND (n.effective_at,n.version)>(c.effective_at,c.version)
                  ) FOR UPDATE OF c
            """),
            dict(org=org, user=actor, campaign=campaign, now=now, expires=expires),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Eligible published coupon campaign required")
    campaign_rules = row["rules"]
    rules = campaign_rules.get("coupon") if isinstance(campaign_rules, dict) else None
    if not isinstance(rules, dict):
        raise LedgerConflict("Reviewed coupon rules required")
    kinds = rules.get("eligible_kinds")
    max_total, max_user = rules.get("max_total"), rules.get("max_per_user")
    minimum = rules.get("minimum_minor")
    if (
        rules.get("currency") != currency
        or not isinstance(kinds, list)
        or kind not in kinds
        or type(max_total) is not int
        or type(max_user) is not int
        or not 0 < max_user <= max_total <= 2**63 - 1
        or type(minimum) is not int
        or not 0 < minimum <= catalog_minor
    ):
        raise LedgerConflict("Coupon campaign eligibility unavailable")
    usage = (
        conn.execute(
            text("""
            SELECT count(*) AS total,count(*) FILTER (WHERE user_id=:user) AS per_user
            FROM commerce.coupon_redemptions
            WHERE campaign_id=:campaign AND status IN ('RESERVED','REDEEMED')
        """),
            dict(campaign=campaign, user=actor),
        )
        .mappings()
        .one()
    )
    if usage["total"] >= max_total or usage["per_user"] >= max_user:
        raise LedgerConflict("Coupon usage limit reached")
    return coupon_discount(
        catalog_minor,
        fixed_minor=rules.get("fixed_minor", 0),
        basis_points=rules.get("basis_points", 0),
    )


def record_coupon(
    conn: Connection,
    org: UUID,
    actor: UUID,
    campaign: UUID,
    order: UUID,
    currency: str,
    catalog_minor: int,
    discount: int,
    payable: int,
    now: datetime,
) -> None:
    """Record in the same transaction as the locked quote and order."""
    conn.execute(
        text("""
            INSERT INTO commerce.coupon_redemptions
            (order_id,org_id,user_id,campaign_id,catalog_minor,discount_minor,
             payable_minor,currency,status,reserved_at)
            VALUES (:order,:org,:user,:campaign,:catalog,:discount,:payable,:currency,
                    'RESERVED',:now)
        """),
        dict(
            order=order,
            org=org,
            user=actor,
            campaign=campaign,
            catalog=catalog_minor,
            discount=discount,
            payable=payable,
            currency=currency,
            now=now,
        ),
    )


def _binding(conn: Connection, org: UUID, order: UUID) -> RowMapping | None:
    row = (
        conn.execute(
            text("""
                SELECT o.snapshot,o.amount_minor,o.currency,o.status AS order_status,
                       o.expires_at,r.campaign_id,r.user_id,r.catalog_minor,
                       r.discount_minor,r.payable_minor,r.status,r.payment_id
                FROM commerce.purchase_orders o
                LEFT JOIN commerce.coupon_redemptions r ON r.order_id=o.id AND r.org_id=o.org_id
                WHERE o.org_id=:org AND o.id=:order FOR UPDATE OF o
            """),
            dict(org=org, order=order),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Coupon order unavailable")
    snapshot = row["snapshot"]
    if not isinstance(snapshot, dict):
        raise LedgerConflict("Invalid locked order snapshot")
    if row["campaign_id"] is None:
        if "coupon_campaign_id" in snapshot or "coupon_discount_minor" in snapshot:
            raise LedgerConflict("Missing reserved coupon evidence")
        return None
    net, tax = snapshot.get("net_minor"), snapshot.get("tax_minor")
    inclusive = snapshot.get("tax_inclusive")
    if (
        snapshot.get("coupon_campaign_id") != str(row["campaign_id"])
        or snapshot.get("authorized_actor") != str(row["user_id"])
        or snapshot.get("catalog_amount_minor") != row["catalog_minor"]
        or snapshot.get("coupon_discount_minor") != row["discount_minor"]
        or row["payable_minor"] != row["amount_minor"]
        or type(net) is not int
        or type(tax) is not int
        or type(inclusive) is not bool
        or net < 0
        or tax < 0
        or net + tax != row["payable_minor"]
        or (net + tax if inclusive else net) != row["catalog_minor"] - row["discount_minor"]
    ):
        raise LedgerConflict("Coupon order evidence mismatch")
    return row


def assert_coupon_checkout(conn: Connection, org: UUID, order: UUID) -> None:
    row = _binding(conn, org, order)
    if row is not None and row["status"] != "RESERVED":
        raise LedgerConflict("Coupon reservation unavailable")


def redeem_coupon(conn: Connection, org: UUID, order: UUID, payment: UUID) -> None:
    """Only a verified fulfilled capture may consume the reserved usage."""
    row = _binding(conn, org, order)
    if row is None:
        return
    if row["status"] == "REDEEMED" and row["payment_id"] == payment:
        return
    if row["status"] != "RESERVED" or row["order_status"] != "FULFILLED":
        raise LedgerConflict("Coupon reservation not fulfillable")
    evidence = conn.execute(
        text("""
            SELECT payment_id FROM commerce.order_fulfillments
            WHERE org_id=:org AND order_id=:order AND payment_id=:payment
              AND amount_minor=:amount AND currency=:currency
        """),
        dict(
            org=org,
            order=order,
            payment=payment,
            amount=row["payable_minor"],
            currency=row["currency"],
        ),
    ).scalar_one_or_none()
    if evidence is None:
        raise LedgerConflict("Verified coupon payment required")
    conn.execute(
        text("""
            UPDATE commerce.coupon_redemptions
            SET status='REDEEMED',payment_id=:payment,finalized_at=:now
            WHERE org_id=:org AND order_id=:order AND status='RESERVED'
        """),
        dict(org=org, order=order, payment=payment, now=_now(conn)),
    )


def release_expired_coupon(conn: Connection, org: UUID, order: UUID) -> bool:
    """Release only never-attempted expired/cancelled orders, never uncertain payment."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        row = _binding(conn, org, order)
        if row is None:
            return False
        if row["status"] == "RELEASED":
            return True
        now = _now(conn)
        if row["status"] != "RESERVED" or not (
            row["order_status"] in ("CANCELLED", "EXPIRED")
            or (row["order_status"] == "PENDING" and row["expires_at"] <= now)
        ):
            raise LedgerConflict("Coupon order not safely expired or cancelled")
        attempted = conn.execute(
            text("""
                SELECT EXISTS(SELECT 1 FROM commerce.payment_attempts
                WHERE org_id=:org AND order_id=:order)
            """),
            dict(org=org, order=order),
        ).scalar_one()
        if attempted:
            raise LedgerConflict("Attempted payment requires reconciliation")
        conn.execute(
            text("SELECT id FROM commerce.promotional_campaigns WHERE id=:id FOR UPDATE"),
            dict(id=row["campaign_id"]),
        )
        conn.execute(
            text("""
                UPDATE commerce.purchase_orders SET status='EXPIRED'
                WHERE org_id=:org AND id=:order AND status='PENDING'
            """),
            dict(org=org, order=order),
        )
        conn.execute(
            text("""
                UPDATE commerce.coupon_redemptions SET status='RELEASED',finalized_at=:now
                WHERE org_id=:org AND order_id=:order
            """),
            dict(org=org, order=order, now=now),
        )
        return True
