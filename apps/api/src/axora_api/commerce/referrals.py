"""Internal D-105 attribution and atomic dual promotional rewards.

No public referral codes or activation; trusted caller resolves a reviewed campaign.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .incentives import issue_authorized_promotion
from .ledger import LedgerConflict, _now, _wallet


@dataclass(frozen=True)
class ReferralPolicy:
    currency: str
    minimum_minor: int
    referrer_units: int
    referred_units: int
    validity_seconds: int
    eligible_kinds: list[str]


def _lock_wallets(conn: Connection, first: UUID, second: UUID) -> None:
    if first == second:
        raise LedgerConflict("Self-referral is unavailable")
    for org in sorted((first, second)):
        _wallet(conn, org)


def _personal(conn: Connection, org: UUID, user: UUID) -> None:
    verified = conn.execute(
        text("""
            SELECT u.id FROM iam.users u JOIN iam.organizations o ON o.owner_user_id=u.id
            JOIN iam.organization_members m ON m.org_id=o.id AND m.user_id=u.id
            WHERE u.id=:user AND o.id=:org AND u.status='ACTIVE'
              AND u.email_verified_at IS NOT NULL AND o.status='ACTIVE'
              AND o.kind='PERSONAL' AND m.active FOR UPDATE OF u
        """),
        dict(org=org, user=user),
    ).scalar_one_or_none()
    if verified is None:
        raise LedgerConflict("Verified personal referral participants required")


def _policy(conn: Connection, campaign: UUID, now: datetime) -> ReferralPolicy:
    row = (
        conn.execute(
            text("""
                SELECT rules,budget_units FROM commerce.promotional_campaigns
                WHERE id=:id AND status='PUBLISHED' AND enabled
                  AND starts_at<=:now AND effective_at<=:now
                  AND (ends_at IS NULL OR ends_at>:now) FOR UPDATE
            """),
            dict(id=campaign, now=now),
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row["budget_units"] is None:
        raise LedgerConflict("Published referral campaign unavailable")
    rules = row["rules"].get("referral")
    if not isinstance(rules, dict):
        raise LedgerConflict("Reviewed referral rules required")
    currency = rules.get("currency")
    minimum = rules.get("minimum_minor")
    first = rules.get("referrer_units")
    second = rules.get("referred_units")
    validity = rules.get("validity_seconds")
    kinds = rules.get("eligible_kinds")
    if (
        not isinstance(currency, str)
        or len(currency) != 3
        or not currency.isupper()
        or type(minimum) is not int
        or not 0 < minimum <= 2**63 - 1
        or type(first) is not int
        or not 0 < first <= 2**63 - 1
        or type(second) is not int
        or not 0 < second <= 2**63 - 1
        or type(validity) is not int
        or not 0 < validity <= 315576000
        or not isinstance(kinds, list)
        or not kinds
        or any(
            k not in ("SUBSCRIPTION", "CREDIT_PACK", "CUSTOM_CREDITS", "UPGRADE", "RENEWAL")
            for k in kinds
        )
    ):
        raise LedgerConflict("Invalid reviewed referral campaign")
    return ReferralPolicy(currency, minimum, first, second, validity, kinds)


def _first_payment(conn: Connection, org: UUID, policy: ReferralPolicy) -> RowMapping | None:
    return (
        conn.execute(
            text("""
                SELECT f.payment_id,f.fulfilled_at FROM commerce.order_fulfillments f
                JOIN commerce.purchase_orders o ON o.org_id=f.org_id AND o.id=f.order_id
                WHERE f.org_id=:org AND f.currency=:currency AND f.amount_minor>=:minimum
                  AND o.kind=ANY(:kinds) AND o.status='FULFILLED'
                ORDER BY f.fulfilled_at,f.payment_id LIMIT 1
            """),
            dict(
                org=org,
                currency=policy.currency,
                minimum=policy.minimum_minor,
                kinds=policy.eligible_kinds,
            ),
        )
        .mappings()
        .one_or_none()
    )


def accept_referral(
    conn: Connection,
    campaign: UUID,
    referrer_org: UUID,
    referrer: UUID,
    referred_org: UUID,
    referred: UUID,
) -> UUID:
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    if referrer == referred:
        raise LedgerConflict("Self-referral is unavailable")
    with conn.begin_nested():
        _lock_wallets(conn, referrer_org, referred_org)
        _personal(conn, referrer_org, referrer)
        _personal(conn, referred_org, referred)
        prior = (
            conn.execute(
                text("""
                    SELECT * FROM commerce.referral_attributions
                    WHERE referred_user_id=:user FOR UPDATE
                """),
                dict(user=referred),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if (
                prior["campaign_id"] != campaign
                or prior["referrer_user_id"] != referrer
                or prior["referrer_org_id"] != referrer_org
                or prior["referred_org_id"] != referred_org
            ):
                raise LedgerConflict("Referral attribution already exists")
            return UUID(str(prior["id"]))
        now = _now(conn)
        policy = _policy(conn, campaign, now)
        if _first_payment(conn, referred_org, policy) is not None:
            raise LedgerConflict("Referral must precede first qualifying payment")
        attribution = uuid7()
        conn.execute(
            text("""
                INSERT INTO commerce.referral_attributions
                (id,campaign_id,referrer_user_id,referrer_org_id,referred_user_id,
                 referred_org_id,accepted_at)
                VALUES (:id,:campaign,:referrer,:referrer_org,:referred,:referred_org,:now)
            """),
            dict(
                id=attribution,
                campaign=campaign,
                referrer=referrer,
                referrer_org=referrer_org,
                referred=referred,
                referred_org=referred_org,
                now=now,
            ),
        )
        return attribution


def reward_referral(
    conn: Connection, referred_org: UUID, attribution: UUID, payment: UUID
) -> tuple[UUID, UUID]:
    """Once per first verified qualifying capture, with both grants in one transaction."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        referrer_org = conn.execute(
            text("""
                SELECT referrer_org_id FROM commerce.referral_attributions
                WHERE id=:id AND referred_org_id=:org
            """),
            dict(id=attribution, org=referred_org),
        ).scalar_one_or_none()
        if referrer_org is None:
            raise LedgerConflict("Referral attribution unavailable")
        _lock_wallets(conn, referrer_org, referred_org)
        row = (
            conn.execute(
                text("SELECT * FROM commerce.referral_attributions WHERE id=:id FOR UPDATE"),
                dict(id=attribution),
            )
            .mappings()
            .one()
        )
        if row["payment_id"] is not None:
            if row["payment_id"] != payment:
                raise LedgerConflict("Referral already rewarded for first payment")
            return UUID(str(row["referrer_grant_id"])), UUID(str(row["referred_grant_id"]))
        _personal(conn, referrer_org, row["referrer_user_id"])
        _personal(conn, referred_org, row["referred_user_id"])
        now = _now(conn)
        policy = _policy(conn, row["campaign_id"], now)
        first = _first_payment(conn, referred_org, policy)
        if (
            first is None
            or first["payment_id"] != payment
            or first["fulfilled_at"] < row["accepted_at"]
        ):
            raise LedgerConflict("First qualifying verified payment required")
        reversal = conn.execute(
            text("""
                SELECT EXISTS(
                    SELECT 1 FROM commerce.refunds WHERE org_id=:org AND payment_id=:payment
                    UNION ALL
                    SELECT 1 FROM commerce.chargebacks WHERE org_id=:org AND payment_id=:payment
                )
            """),
            dict(org=referred_org, payment=payment),
        ).scalar_one()
        if reversal:
            raise LedgerConflict("Disputed or refunded payment cannot reward referral")
        grants = (uuid7(), uuid7())
        for grant, org, user, units, side in (
            (grants[0], referrer_org, row["referrer_user_id"], policy.referrer_units, "referrer"),
            (grants[1], referred_org, row["referred_user_id"], policy.referred_units, "referred"),
        ):
            conn.execute(
                text("""
                    INSERT INTO commerce.promotion_grants
                    (id,org_id,user_id,campaign_id,eligibility_key,units,granted_at)
                    VALUES (:id,:org,:user,:campaign,:key,:units,:now)
                """),
                dict(
                    id=grant,
                    org=org,
                    user=user,
                    campaign=row["campaign_id"],
                    key=f"referral:{attribution}:{side}",
                    units=units,
                    now=now,
                ),
            )
            issue_authorized_promotion(
                conn, org, grant, expires_at=now + timedelta(seconds=policy.validity_seconds)
            )
        conn.execute(
            text("""
                UPDATE commerce.referral_attributions SET payment_id=:payment,
                    referrer_grant_id=:first,referred_grant_id=:second,rewarded_at=:now
                WHERE id=:id
            """),
            dict(payment=payment, first=grants[0], second=grants[1], now=now, id=attribution),
        )
        return grants
