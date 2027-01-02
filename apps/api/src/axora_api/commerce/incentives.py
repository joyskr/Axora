"""Internal D-105 arithmetic and issuance from an existing authorized promotion grant.

No trial/coupon/referral admissions or campaign activation. Durable eligibility,
monthly cost reservation and referral attribution need approved successor schema.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid7

from sqlalchemy import Connection, text

from .ledger import LedgerConflict, _journal, _now, _revision, _wallet


@dataclass(frozen=True)
class TrialAdmission:
    expires_at: datetime
    reserved_cost_minor: int


def evaluate_trial(
    *,
    activated_at: datetime,
    now: datetime,
    verified_new_user: bool,
    already_reserved_or_used: bool,
    model_eligible: bool,
    output_count: int,
    budget_minor: int,
    committed_minor: int,
    cost_minor: int,
) -> TrialAdmission:
    """Pure eligibility calculation; caller must lock and persist before dispatch."""
    if (
        activated_at.tzinfo is None
        or now.tzinfo is None
        or not activated_at <= now < activated_at + timedelta(hours=24)
        or not verified_new_user
        or already_reserved_or_used
        or not model_eligible
        or type(output_count) is not int
        or output_count != 1
        or any(type(v) is not int for v in (budget_minor, committed_minor, cost_minor))
        or not 0 <= committed_minor <= budget_minor <= 2**63 - 1
        or not 0 < cost_minor <= budget_minor - committed_minor
    ):
        raise LedgerConflict("Trial ineligible or monthly budget unavailable")
    return TrialAdmission(activated_at + timedelta(hours=24), cost_minor)


def coupon_discount(amount_minor: int, *, fixed_minor: int = 0, basis_points: int = 0) -> int:
    """Round percentage discounts down; no stacked or zero-payable orders here."""
    if (
        any(type(v) is not int for v in (amount_minor, fixed_minor, basis_points))
        or not 0 < amount_minor <= 2**63 - 1
        or not 0 <= fixed_minor < amount_minor
        or not 0 <= basis_points < 10000
        or bool(fixed_minor) == bool(basis_points)
    ):
        raise LedgerConflict("Invalid approved coupon calculation")
    discount = fixed_minor or amount_minor * basis_points // 10000
    if not 0 < discount < amount_minor:
        raise LedgerConflict("Coupon must preserve a positive payable amount")
    return discount


def issue_authorized_promotion(
    conn: Connection, org: UUID, grant: UUID, *, expires_at: datetime
) -> UUID:
    """Materialize a preauthorized grant once; does not decide or create eligibility."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        wallet = _wallet(conn, org)
        now = _now(conn)
        evidence = (
            conn.execute(
                text("""
                SELECT g.units,g.granted_at,g.campaign_id,c.ends_at,c.starts_at,c.effective_at,
                       c.status,c.enabled,c.budget_units
                FROM commerce.promotion_grants g
                JOIN commerce.promotional_campaigns c ON c.id=g.campaign_id
                JOIN iam.users u ON u.id=g.user_id
                JOIN iam.organization_members m ON m.org_id=g.org_id AND m.user_id=g.user_id
                WHERE g.org_id=:org AND g.id=:grant AND u.status='ACTIVE'
                  AND u.email_verified_at IS NOT NULL AND m.active
                FOR UPDATE OF g,c
                """),
                dict(org=org, grant=grant),
            )
            .mappings()
            .one_or_none()
        )
        if evidence is None:
            raise LedgerConflict("Authorized promotion grant unavailable")
        key = f"promotion:{grant}"
        prior = (
            conn.execute(
                text("""
                SELECT id,granted_units,expires_at,promo_grant_id FROM commerce.credit_allocations
                WHERE org_id=:org AND source_key=:key
                """),
                dict(org=org, key=key),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if (
                prior["granted_units"] != evidence["units"]
                or prior["expires_at"] != expires_at
                or prior["promo_grant_id"] != grant
            ):
                raise LedgerConflict("Conflicting promotion grant replay")
            return UUID(str(prior["id"]))
        if (
            expires_at.tzinfo is None
            or not evidence["granted_at"] <= now < expires_at
            or evidence["status"] != "PUBLISHED"
            or not evidence["enabled"]
            or not evidence["starts_at"] <= evidence["granted_at"]
            or evidence["effective_at"] > evidence["granted_at"]
            or (evidence["ends_at"] is not None and now >= evidence["ends_at"])
            or evidence["budget_units"] is None
        ):
            raise LedgerConflict("Promotion publication, validity or budget unavailable")
        granted = conn.execute(
            text("""SELECT COALESCE(sum(units),0) FROM commerce.promotion_grants
            WHERE campaign_id=:id"""),
            dict(id=evidence["campaign_id"]),
        ).scalar_one()
        if granted > evidence["budget_units"]:
            raise LedgerConflict("Promotion credit budget exceeded")
        allocation = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.credit_allocations
            (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,
             issued_at,expires_at,promo_grant_id,source_key)
            VALUES (:id,:org,:wallet,'PROMOTIONAL','PROMOTIONAL','PROMOTIONAL',
                    :units,:now,:expires,:grant,:key)
            """),
            dict(
                id=allocation,
                org=org,
                wallet=wallet,
                units=evidence["units"],
                now=now,
                expires=expires_at,
                grant=grant,
                key=key,
            ),
        )
        conn.execute(
            text("""
            INSERT INTO commerce.credit_balances
            (org_id,allocation_id,available_units,reserved_units,used_units,frozen_units,
             expired_units,revoked_units) VALUES (:org,:id,:units,0,0,0,0,0)
            """),
            dict(org=org, id=allocation, units=evidence["units"]),
        )
        _journal(
            conn,
            org,
            allocation,
            uuid7(),
            0,
            "GRANT",
            "SOURCE",
            "AVAILABLE",
            evidence["units"],
            now,
            "AUTHORIZED_PROMOTION_GRANT",
            None,
        )
        _revision(conn, org)
        return allocation
