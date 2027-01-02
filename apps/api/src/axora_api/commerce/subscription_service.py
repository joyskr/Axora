"""Internal, caller-owned initial paid activation and allocation cycle issuance.

Payment coordinator must verify signatures, tax and authorization and create the
locked order snapshot/fulfillment first. No live mutation API is exposed.
Period ID equals its initial order ID, providing durable replay/provenance using
existing schema. Renewal/upgrade transitions are separate future operations.
"""

import json
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid7

from pydantic import ValidationError
from sqlalchemy import Connection, RowMapping, text

from ..identity.provisioning import Entitlements
from .cycles import anchored_boundary
from .ledger import LedgerConflict, _journal, _now, _revision, _wallet


def _verified_order(
    conn: Connection,
    org: UUID,
    order: UUID,
    *,
    kind: Literal["SUBSCRIPTION", "RENEWAL", "UPGRADE"] | None = "SUBSCRIPTION",
) -> RowMapping:
    row = (
        conn.execute(
            text("""
        SELECT o.snapshot,o.amount_minor,o.currency,o.billing_account_id,f.payment_id,
               f.fulfilled_at,b.region
        FROM commerce.purchase_orders o
        JOIN commerce.order_fulfillments f ON f.org_id=o.org_id AND f.order_id=o.id
          AND f.amount_minor=o.amount_minor AND f.currency=o.currency
        JOIN commerce.payment_transactions p ON p.org_id=f.org_id
          AND p.order_id=f.order_id AND p.id=f.payment_id
          AND p.amount_minor=f.amount_minor AND p.currency=f.currency
        JOIN commerce.payment_attempts a ON a.org_id=p.org_id AND a.order_id=p.order_id
          AND a.id=p.attempt_id AND a.provider_id=p.provider_id
        JOIN commerce.billing_accounts b ON b.org_id=o.org_id AND b.id=o.billing_account_id
        WHERE o.org_id=:org AND o.id=:order AND o.status='FULFILLED'
          AND (CAST(:kind AS text) IS NULL AND o.kind IN ('SUBSCRIPTION','RENEWAL')
               OR o.kind=CAST(:kind AS text)) AND o.amount_minor>0 AND a.status='SUCCEEDED'
        FOR UPDATE OF o
        """),
            dict(
                org=org,
                order=order,
                kind=kind,
            ),
        )
        .mappings()
        .one_or_none()
    )
    if row is None or not isinstance(row["snapshot"], dict):
        raise LedgerConflict("Verified subscription fulfillment required")
    return row


def activate_initial_paid_period(conn: Connection, org: UUID, order: UUID) -> UUID:
    """Materialize one paid period and its immutable cycle boundaries, exactly once."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        verified = _verified_order(conn, org, order)
        now = _now(conn)
        try:
            version = UUID(str(verified["snapshot"]["plan_version_id"]))
            price = UUID(str(verified["snapshot"]["price_id"]))
        except KeyError, ValueError:
            raise LedgerConflict("Invalid locked subscription snapshot") from None
        prior = (
            conn.execute(
                text("""
            SELECT subscription_id,plan_version_id,price_id,charge_minor,currency
            FROM commerce.subscription_periods WHERE org_id=:org AND id=:order
            """),
                dict(org=org, order=order),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if (
                prior["plan_version_id"] != version
                or prior["price_id"] != price
                or prior["charge_minor"] != verified["amount_minor"]
                or prior["currency"] != verified["currency"]
            ):
                raise LedgerConflict("Conflicting activation replay")
            return UUID(str(prior["subscription_id"]))
        plan = (
            conn.execute(
                text("""
            SELECT v.entitlements,v.allocation_units,v.allocation_frequency,r.billing_interval
            FROM commerce.plan_versions v JOIN commerce.subscription_plans p ON p.id=v.plan_id
            JOIN commerce.plan_prices r ON r.plan_version_id=v.id
            WHERE v.id=:version AND r.id=:price AND p.code<>'FREE'
              AND v.status IN ('PUBLISHED','ARCHIVED')
              AND v.effective_at<=:fulfilled AND r.amount_minor>0
              AND r.region=:region AND r.currency=:currency
            """),
                dict(
                    version=version,
                    price=price,
                    fulfilled=verified["fulfilled_at"],
                    region=verified["region"],
                    currency=verified["currency"],
                ),
            )
            .mappings()
            .one_or_none()
        )
        if plan is None:
            raise LedgerConflict("Locked paid plan or price unavailable")
        try:
            entitlement = Entitlements.model_validate(plan["entitlements"])
        except ValidationError:
            raise LedgerConflict("Invalid paid entitlements") from None
        start = verified["fulfilled_at"]
        end = anchored_boundary(start, plan["billing_interval"], 1)
        if not start <= now < end:
            raise LedgerConflict("Paid period not current; reconcile capture")
        months = {"MONTHLY": 1, "QUARTERLY": 3, "ANNUAL": 12}
        paid_months = months[plan["billing_interval"]]
        allocation_months = months[plan["allocation_frequency"]]
        if paid_months % allocation_months:
            raise LedgerConflict("Allocation cycle exceeds funded period")
        if (
            conn.execute(
                text("""
            SELECT id FROM commerce.subscriptions WHERE org_id=:org
            AND status IN ('PENDING','ACTIVE','PAST_DUE') FOR UPDATE
            """),
                dict(org=org),
            ).scalar_one_or_none()
            is not None
        ):
            raise LedgerConflict("Initial activation cannot replace existing subscription")
        # Use the same tenant storage lock as the other resource writers.
        changed = conn.execute(
            text("""
            UPDATE assets.storage_usage SET quota_bytes=:quota,revision=revision+1 WHERE org_id=:org
              AND used_bytes+reserved_bytes<=:quota
            """),
            dict(org=org, quota=entitlement.storage_quota_bytes),
        ).rowcount
        if changed != 1:
            raise LedgerConflict("Storage quota unavailable or exceeded")
        subscription = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.subscriptions
            (id,org_id,billing_account_id,status,auto_renew,billing_anchor)
            VALUES (:id,:org,:billing,'ACTIVE',false,:start)
            """),
            dict(id=subscription, org=org, billing=verified["billing_account_id"], start=start),
        )
        conn.execute(
            text("""
            INSERT INTO commerce.subscription_periods
            (id,org_id,subscription_id,plan_version_id,price_id,starts_at,ends_at,billing_interval,
             charge_minor,currency,entitlement_snapshot)
            VALUES (:id,:org,:sub,:version,:price,:start,:end,:interval,
                    :amount,:currency,CAST(:entitlements AS jsonb))
            """),
            dict(
                id=order,
                org=org,
                sub=subscription,
                version=version,
                price=price,
                start=start,
                end=end,
                interval=plan["billing_interval"],
                amount=verified["amount_minor"],
                currency=verified["currency"],
                entitlements=json.dumps(entitlement.model_dump(mode="json")),
            ),
        )
        for index in range(paid_months // allocation_months):
            conn.execute(
                text("""
                INSERT INTO commerce.allocation_cycles
                (id,org_id,period_id,cycle_no,starts_at,ends_at,units)
                VALUES (:id,:org,:period,:index,:start,:end,:units)
                """),
                dict(
                    id=uuid7(),
                    org=org,
                    period=order,
                    index=index,
                    start=anchored_boundary(start, plan["allocation_frequency"], index),
                    end=anchored_boundary(start, plan["allocation_frequency"], index + 1),
                    units=plan["allocation_units"],
                ),
            )
        return subscription


def _issue_base_cycle(conn: Connection, org: UUID, period: UUID) -> UUID | None:
    """Issue the currently funded cycle only; no advance/catch-up issuance."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        wallet = _wallet(conn, org)
        verified = _verified_order(conn, org, period, kind=None)
        now = _now(conn)
        row = (
            conn.execute(
                text("""
            SELECT c.id,c.units,c.ends_at,c.issued_at,p.plan_version_id,p.price_id,
                   p.charge_minor,p.currency
            FROM commerce.allocation_cycles c JOIN commerce.subscription_periods p
              ON p.org_id=c.org_id AND p.id=c.period_id
            JOIN commerce.subscriptions s ON s.org_id=p.org_id AND s.id=p.subscription_id
            WHERE c.org_id=:org AND p.id=:period AND s.status='ACTIVE'
              AND c.starts_at<=:now AND c.ends_at>:now
              AND p.starts_at<=:now AND p.ends_at>=c.ends_at
            FOR UPDATE OF c
            """),
                dict(org=org, period=period, now=now),
            )
            .mappings()
            .one_or_none()
        )
        if (
            row is None
            or str(row["plan_version_id"]) != verified["snapshot"].get("plan_version_id")
            or str(row["price_id"]) != verified["snapshot"].get("price_id")
            or row["charge_minor"] != verified["amount_minor"]
            or row["currency"] != verified["currency"]
        ):
            raise LedgerConflict("No matching funded active cycle")
        key = f"subscription-cycle:{row['id']}"
        prior = (
            conn.execute(
                text("""
            SELECT id,granted_units,expires_at,payment_id FROM commerce.credit_allocations
            WHERE org_id=:org AND source_key=:key
            """),
                dict(org=org, key=key),
            )
            .mappings()
            .one_or_none()
        )
        if row["issued_at"] is not None:
            if row["units"] == 0 and prior is None:
                return None
            if (
                prior is None
                or prior["granted_units"] != row["units"]
                or prior["expires_at"] != row["ends_at"]
                or prior["payment_id"] != verified["payment_id"]
            ):
                raise LedgerConflict("Cycle issuance projection inconsistent")
            return UUID(str(prior["id"]))
        if prior is not None:
            raise LedgerConflict("Inconsistent unissued cycle")
        allocation = None
        if row["units"]:
            allocation = uuid7()
            conn.execute(
                text("""
                INSERT INTO commerce.credit_allocations
                (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,
                 issued_at,expires_at,payment_id,cycle_id,source_key)
                VALUES (:id,:org,:wallet,'SUBSCRIPTION','SUBSCRIPTION','PAID',:units,
                        :now,:end,:payment,:cycle,:key)
                """),
                dict(
                    id=allocation,
                    org=org,
                    wallet=wallet,
                    units=row["units"],
                    now=now,
                    end=row["ends_at"],
                    payment=verified["payment_id"],
                    cycle=row["id"],
                    key=key,
                ),
            )
            conn.execute(
                text("""
                INSERT INTO commerce.credit_balances
                (org_id,allocation_id,available_units,reserved_units,used_units,frozen_units,
                 expired_units,revoked_units) VALUES (:org,:id,:units,0,0,0,0,0)
                """),
                dict(org=org, id=allocation, units=row["units"]),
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
                row["units"],
                now,
                "VERIFIED_SUBSCRIPTION_CYCLE",
                None,
            )
            _revision(conn, org)
        conn.execute(
            text("""
            UPDATE commerce.allocation_cycles SET issued_at=:now WHERE org_id=:org AND id=:id
            """),
            dict(now=now, org=org, id=row["id"]),
        )
        return allocation


def issue_current_subscription_cycle(conn: Connection, org: UUID, period: UUID) -> UUID | None:
    """Issue base and upgrade-funded lots atomically, never in advance."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        base = _issue_base_cycle(conn, org, period)
        wallet = _wallet(conn, org)
        now = _now(conn)
        cycle = (
            conn.execute(
                text("""
                SELECT c.id,c.starts_at,c.ends_at,p.subscription_id
                FROM commerce.allocation_cycles c JOIN commerce.subscription_periods p
                  ON p.org_id=c.org_id AND p.id=c.period_id
                WHERE c.org_id=:org AND c.period_id=:period
                  AND c.starts_at<=:now AND c.ends_at>:now AND c.issued_at IS NOT NULL
                FOR UPDATE OF c
                """),
                dict(org=org, period=period, now=now),
            )
            .mappings()
            .one_or_none()
        )
        if cycle is None:
            raise LedgerConflict("Funded allocation cycle changed")
        upgrades = (
            conn.execute(
                text("""
                SELECT id,target_plan_version_id,quote_snapshot FROM commerce.subscription_changes
                WHERE org_id=:org AND subscription_id=:sub AND status='APPLIED'
                  AND kind='UPGRADE' AND quote_snapshot->>'period_id'=:period
                ORDER BY effective_at,id
                """),
                dict(org=org, sub=cycle["subscription_id"], period=str(period)),
            )
            .mappings()
            .all()
        )
        for upgrade in upgrades:
            snapshot = upgrade["quote_snapshot"]
            order = UUID(str(snapshot["bound_order_id"]))
            verified = _verified_order(conn, org, order, kind="UPGRADE")
            evidence = verified["snapshot"]
            if (
                evidence.get("quote_id") != str(upgrade["id"])
                or evidence.get("period_id") != str(period)
                or evidence.get("plan_version_id") != str(upgrade["target_plan_version_id"])
                or evidence.get("price_id") != snapshot["price_id"]
                or evidence.get("allocation_cycle_id") != snapshot["allocation_cycle_id"]
                or evidence.get("extra_credit_units") != snapshot["extra_credit_units"]
                or verified["payment_id"] != UUID(str(snapshot["applied_payment_id"]))
                or verified["amount_minor"] != snapshot["bound_total_minor"]
            ):
                raise LedgerConflict("Applied upgrade payment provenance inconsistent")
            if (
                snapshot["allocation_cycle_id"] != str(cycle["id"])
                and cycle["starts_at"] < datetime.fromisoformat(snapshot["applied_at"])
            ):
                continue
            units = (
                snapshot["extra_credit_units"]
                if snapshot["allocation_cycle_id"] == str(cycle["id"])
                else snapshot["full_increment_units"]
            )
            if type(units) is not int or not 0 <= units <= 2**63 - 1:
                raise LedgerConflict("Invalid applied upgrade units")
            if not units:
                continue
            key = f"subscription-upgrade:{upgrade['id']}:{cycle['id']}"
            prior = (
                conn.execute(
                    text("""
                    SELECT granted_units,expires_at,payment_id,cycle_id
                    FROM commerce.credit_allocations WHERE org_id=:org AND source_key=:key
                    """),
                    dict(org=org, key=key),
                )
                .mappings()
                .one_or_none()
            )
            if prior is not None:
                if (
                    prior["granted_units"] != units
                    or prior["expires_at"] != cycle["ends_at"]
                    or prior["cycle_id"] != cycle["id"]
                    or prior["payment_id"] != verified["payment_id"]
                ):
                    raise LedgerConflict("Upgrade grant projection inconsistent")
                continue
            allocation = uuid7()
            conn.execute(
                text("""
                INSERT INTO commerce.credit_allocations
                (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,
                 issued_at,expires_at,payment_id,cycle_id,source_key)
                VALUES (:id,:org,:wallet,'SUBSCRIPTION','SUBSCRIPTION','PAID',:units,
                        :now,:end,:payment,:cycle,:key)
                """),
                dict(
                    id=allocation,
                    org=org,
                    wallet=wallet,
                    units=units,
                    now=now,
                    end=cycle["ends_at"],
                    payment=verified["payment_id"],
                    cycle=cycle["id"],
                    key=key,
                ),
            )
            conn.execute(
                text("""
                INSERT INTO commerce.credit_balances
                (org_id,allocation_id,available_units,reserved_units,used_units,frozen_units,
                 expired_units,revoked_units) VALUES (:org,:id,:units,0,0,0,0,0)
                """),
                dict(org=org, id=allocation, units=units),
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
                units,
                now,
                "VERIFIED_SUBSCRIPTION_UPGRADE",
                None,
            )
            _revision(conn, org)
        return base
