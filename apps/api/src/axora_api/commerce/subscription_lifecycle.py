"""Internal subscription transitions. No provider request or public write route.

Wallet-first transaction lock serializes lifecycle, allocation and financial changes.
Payment/mandate verification and tax calculation remain coordinator prerequisites.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid7

from pydantic import ValidationError
from sqlalchemy import Connection, RowMapping, text

from ..identity.provisioning import Entitlements
from .cycles import anchored_boundary, prorate_difference
from .ledger import LedgerConflict, _now, _wallet, expire_available
from .subscription_effective import APPLIED_UPGRADE
from .subscription_service import _verified_order

ChangeKind = Literal["UPGRADE", "DOWNGRADE", "INTERVAL_CHANGE"]


def _require_transaction(conn: Connection, org: UUID) -> None:
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    _wallet(conn, org)


def _latest(conn: Connection, org: UUID) -> RowMapping:
    row = (
        conn.execute(
            text(
                """
        SELECT s.id AS subscription_id,s.status,s.auto_renew,s.billing_anchor,s.billing_account_id,
               p.id AS period_id,v.id AS plan_version_id,r.id AS price_id,p.starts_at,p.ends_at,
               p.billing_interval,
               p.currency,CASE WHEN u.id IS NULL THEN p.entitlement_snapshot
                 ELSE u.quote_snapshot->'applied_entitlements' END AS entitlement_snapshot,
               v.plan_id,v.allocation_frequency,v.allocation_units,
               r.amount_minor AS base_price,b.region
        FROM commerce.subscriptions s
        JOIN commerce.subscription_periods p ON p.org_id=s.org_id AND p.subscription_id=s.id
        """
                + APPLIED_UPGRADE
                + """
        JOIN commerce.plan_versions v
          ON v.id=CASE WHEN u.id IS NULL THEN p.plan_version_id ELSE u.target_plan_version_id END
        JOIN commerce.plan_prices r ON r.plan_version_id=v.id AND r.id=
          CASE WHEN u.id IS NULL THEN p.price_id ELSE (u.quote_snapshot->>'price_id')::uuid END
        JOIN commerce.billing_accounts b ON b.org_id=s.org_id AND b.id=s.billing_account_id
        WHERE s.org_id=:org AND s.status IN ('ACTIVE','PAST_DUE')
        ORDER BY p.ends_at DESC LIMIT 1 FOR UPDATE OF s,p
        """
            ),
            dict(org=org),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("No paid subscription")
    return row


def _target(
    conn: Connection, plan: UUID, price: UUID, region: str, currency: str, effective: datetime
) -> RowMapping:
    row = (
        conn.execute(
            text("""
        SELECT v.id AS version_id,v.plan_id,v.entitlements,v.allocation_units,
               v.allocation_frequency,r.id AS price_id,r.amount_minor,r.billing_interval
        FROM commerce.plan_versions v JOIN commerce.subscription_plans p ON p.id=v.plan_id
        JOIN commerce.plan_prices r ON r.plan_version_id=v.id
        WHERE v.id=:version AND r.id=:price AND p.code<>'FREE' AND p.archived_at IS NULL
          AND v.status='PUBLISHED' AND v.effective_at<=:at
          AND r.region=:region AND r.currency=:currency AND r.amount_minor>0
          AND NOT EXISTS (SELECT 1 FROM commerce.plan_versions newer
             WHERE newer.plan_id=v.plan_id AND newer.status IN ('PUBLISHED','ARCHIVED')
               AND newer.effective_at<=:at
               AND (newer.effective_at,newer.version)>(v.effective_at,v.version))
        """),
            dict(version=plan, price=price, region=region, currency=currency, at=effective),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Target plan/price not currently eligible")
    months = {"MONTHLY": 1, "QUARTERLY": 3, "ANNUAL": 12}
    if months[row["billing_interval"]] % months[row["allocation_frequency"]]:
        raise LedgerConflict("Allocation cycle exceeds funded period")
    return row


def _entitlements(raw: object) -> Entitlements:
    try:
        return Entitlements.model_validate(raw)
    except ValidationError:
        raise LedgerConflict("Invalid entitlement configuration") from None


def _storage(conn: Connection, org: UUID) -> RowMapping:
    row = (
        conn.execute(
            text("""
        SELECT used_bytes,reserved_bytes,quota_bytes FROM assets.storage_usage
        WHERE org_id=:org FOR UPDATE
        """),
            dict(org=org),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Storage projection unavailable")
    return row


def _snapshot(row: RowMapping) -> dict[str, object]:
    if not isinstance(row["quote_snapshot"], dict):
        raise LedgerConflict("Invalid change snapshot")
    return dict(row["quote_snapshot"])


def quote_change(
    conn: Connection, org: UUID, version: UUID, price: UUID, kind: ChangeKind
) -> dict[str, object]:
    """Persist an internal pre-tax quote. Public quote/tax integration stays gated."""
    if kind not in ("UPGRADE", "DOWNGRADE", "INTERVAL_CHANGE"):
        raise LedgerConflict("Unknown change kind")
    _require_transaction(conn, org)
    with conn.begin_nested():
        current = _latest(conn, org)
        now = _now(conn)
        if current["status"] != "ACTIVE" or not current["starts_at"] <= now < current["ends_at"]:
            raise LedgerConflict("Current paid period unavailable")
        target = _target(conn, version, price, current["region"], current["currency"], now)
        same_interval = target["billing_interval"] == current["billing_interval"]
        if kind == "INTERVAL_CHANGE":
            if same_interval:
                raise LedgerConflict("Billing frequency unchanged")
        elif (
            not same_interval
            or target["plan_id"] == current["plan_id"]
            or (kind == "UPGRADE" and target["amount_minor"] <= current["base_price"])
            or (kind == "DOWNGRADE" and target["amount_minor"] >= current["base_price"])
        ):
            raise LedgerConflict("Incompatible tier transition")
        current_ent = _entitlements(current["entitlement_snapshot"])
        entitlement = _entitlements(target["entitlements"])
        storage = _storage(conn, org)
        used = int(storage["used_bytes"])
        reserved = int(storage["reserved_bytes"])
        quota = entitlement.storage_quota_bytes
        excess = max(0, used + reserved - quota)
        lower = kind == "DOWNGRADE" or (
            kind == "INTERVAL_CHANGE" and quota < current_ent.storage_quota_bytes
        )
        eligible = excess == 0
        amount = int(target["amount_minor"])
        extra = 0
        effective = current["ends_at"]
        cycle: RowMapping | None = None
        if kind == "UPGRADE":
            if (
                target["allocation_frequency"] != current["allocation_frequency"]
                or target["allocation_units"] < current["allocation_units"]
            ):
                raise LedgerConflict("Incompatible upgrade allocation schedule")
            cycle = (
                conn.execute(
                    text("""
                SELECT id,starts_at,ends_at,units FROM commerce.allocation_cycles
                WHERE org_id=:org AND period_id=:period AND starts_at<=:now AND ends_at>:now
                """),
                    dict(org=org, period=current["period_id"], now=now),
                )
                .mappings()
                .one_or_none()
            )
            if cycle is None:
                raise LedgerConflict("Current allocation cycle missing")
            amount = prorate_difference(
                current["base_price"],
                target["amount_minor"],
                current["starts_at"],
                current["ends_at"],
                now,
                money=True,
            )
            extra = prorate_difference(
                current["allocation_units"],
                target["allocation_units"],
                cycle["starts_at"],
                cycle["ends_at"],
                now,
                money=False,
            )
            effective = now
        quote = uuid7()
        expires = min(now + timedelta(minutes=5), current["ends_at"])
        if cycle is not None:
            expires = min(expires, cycle["ends_at"])
        snapshot = dict(
            id=str(quote),
            period_id=str(current["period_id"]),
            price_id=str(price),
            amount_minor=amount,
            currency=current["currency"],
            extra_credit_units=extra,
            effective_at=effective.isoformat(),
            expires_at=expires.isoformat(),
            target_quota_bytes=quota,
            used_bytes=used,
            reserved_bytes=reserved,
            excess_bytes=excess,
            storage_eligible=eligible,
            storage_blocking_reason="STORAGE_QUOTA_EXCEEDED" if lower and not eligible else None,
            lower_paid=lower,
            base_plan_version_id=str(current["plan_version_id"]),
            base_price_id=str(current["price_id"]),
            allocation_cycle_id=str(cycle["id"]) if cycle is not None else None,
        )
        conn.execute(
            text("""
            INSERT INTO commerce.subscription_changes
            (id,org_id,subscription_id,target_plan_version_id,kind,status,effective_at,quote_snapshot)
            VALUES (:id,:org,:sub,:version,:kind,'REQUESTED',:at,CAST(:snapshot AS jsonb))
            """),
            dict(
                id=quote,
                org=org,
                sub=current["subscription_id"],
                version=version,
                kind=kind,
                at=effective,
                snapshot=json.dumps(snapshot),
            ),
        )
        return snapshot


def confirm_scheduled_change(conn: Connection, org: UUID, quote: UUID) -> UUID:
    _require_transaction(conn, org)
    with conn.begin_nested():
        current = _latest(conn, org)
        row = (
            conn.execute(
                text("""
            SELECT id,kind,status,target_plan_version_id,effective_at,quote_snapshot
            FROM commerce.subscription_changes WHERE org_id=:org AND id=:id AND subscription_id=:sub
            FOR UPDATE
            """),
                dict(org=org, id=quote, sub=current["subscription_id"]),
            )
            .mappings()
            .one_or_none()
        )
        if row is None or row["kind"] not in ("DOWNGRADE", "INTERVAL_CHANGE"):
            raise LedgerConflict("Scheduled change quote required")
        snapshot = _snapshot(row)
        if row["status"] == "SCHEDULED":
            return quote
        now = _now(conn)
        if (
            row["status"] != "REQUESTED"
            or snapshot["period_id"] != str(current["period_id"])
            or now >= datetime.fromisoformat(str(snapshot["expires_at"]))
            or row["effective_at"] != current["ends_at"]
        ):
            raise LedgerConflict("Change quote stale")
        target = _target(
            conn,
            row["target_plan_version_id"],
            UUID(str(snapshot["price_id"])),
            current["region"],
            current["currency"],
            now,
        )
        quota = _entitlements(target["entitlements"]).storage_quota_bytes
        storage = _storage(conn, org)
        if snapshot["lower_paid"] and storage["used_bytes"] + storage["reserved_bytes"] > quota:
            raise LedgerConflict("STORAGE_QUOTA_EXCEEDED")
        # Do not silently supersede an existing scheduled or pending payment change.
        if (
            conn.execute(
                text("""
            SELECT id FROM commerce.subscription_changes
            WHERE org_id=:org AND subscription_id=:sub AND status IN ('SCHEDULED','PENDING_PAYMENT')
            LIMIT 1
            """),
                dict(org=org, sub=current["subscription_id"]),
            ).scalar_one_or_none()
            is not None
        ):
            raise LedgerConflict("Existing scheduled change")
        conn.execute(
            text("""
            UPDATE commerce.subscription_changes SET status='SCHEDULED' WHERE org_id=:org AND id=:id
            """),
            dict(org=org, id=quote),
        )
        # Disable old plan auto charge; future renewal must authorize scheduled target.
        conn.execute(
            text("""
            UPDATE commerce.subscriptions SET auto_renew=false,revision=revision+1
            WHERE org_id=:org AND id=:sub
            """),
            dict(org=org, sub=current["subscription_id"]),
        )
        return quote


def schedule_cancel(conn: Connection, org: UUID) -> UUID:
    """No quota check: cancellation stops renewal, retains paid entitlement to end."""
    _require_transaction(conn, org)
    with conn.begin_nested():
        current = _latest(conn, org)
        existing = conn.execute(
            text("""
            SELECT id FROM commerce.subscription_changes
            WHERE org_id=:org AND subscription_id=:sub AND kind='CANCEL' AND status='SCHEDULED'
            """),
            dict(org=org, sub=current["subscription_id"]),
        ).scalar_one_or_none()
        if existing is not None:
            return UUID(str(existing))
        conn.execute(
            text("""
            UPDATE commerce.subscription_changes SET status='CANCELLED'
            WHERE org_id=:org AND subscription_id=:sub
              AND status IN ('REQUESTED','SCHEDULED')
            """),
            dict(org=org, sub=current["subscription_id"]),
        )
        change = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.subscription_changes
            (id,org_id,subscription_id,kind,status,effective_at,quote_snapshot)
            VALUES (:id,:org,:sub,'CANCEL','SCHEDULED',:at,CAST(:snapshot AS jsonb))
            """),
            dict(
                id=change,
                org=org,
                sub=current["subscription_id"],
                at=current["ends_at"],
                snapshot=json.dumps({"period_id": str(current["period_id"])}),
            ),
        )
        conn.execute(
            text("""
            UPDATE commerce.subscriptions SET auto_renew=false,revision=revision+1
            WHERE org_id=:org AND id=:sub
            """),
            dict(org=org, sub=current["subscription_id"]),
        )
        return change


def expire_paid_subscription(conn: Connection, org: UUID) -> bool:
    """End elapsed entitlement; preserve assets, reservations and purchased credits."""
    _require_transaction(conn, org)
    with conn.begin_nested():
        # Already ended is a harmless repeat.
        if (
            conn.execute(
                text("""
            SELECT id FROM commerce.subscriptions WHERE org_id=:org
              AND status IN ('ACTIVE','PAST_DUE')
            """),
                dict(org=org),
            ).scalar_one_or_none()
            is None
        ):
            return False
        current = _latest(conn, org)
        now = _now(conn)
        if now < current["ends_at"]:
            return False
        cancelled = conn.execute(
            text("""
            SELECT id FROM commerce.subscription_changes WHERE org_id=:org AND subscription_id=:sub
              AND kind='CANCEL' AND status='SCHEDULED' AND effective_at<=:now
            """),
            dict(org=org, sub=current["subscription_id"], now=now),
        ).scalar_one_or_none()
        free = (
            conn.execute(
                text("""
            SELECT v.entitlements,v.allocation_units FROM commerce.plan_versions v
            JOIN commerce.subscription_plans p ON p.id=v.plan_id
            WHERE p.code='FREE' AND p.archived_at IS NULL AND v.status='PUBLISHED'
              AND v.effective_at<=:now ORDER BY v.effective_at DESC,v.version DESC LIMIT 1
            """),
                dict(now=now),
            )
            .mappings()
            .one_or_none()
        )
        if free is None or free["allocation_units"] != 0:
            raise LedgerConflict("Free configuration unavailable; reconcile expiry")
        quota = _entitlements(free["entitlements"]).storage_quota_bytes
        _storage(conn, org)
        conn.execute(
            text("""
            UPDATE assets.storage_usage SET quota_bytes=:quota,revision=revision+1 WHERE org_id=:org
            """),
            dict(org=org, quota=quota),
        )
        expire_available(conn, org)
        conn.execute(
            text("""
            UPDATE commerce.subscriptions SET status=:status,auto_renew=false,revision=revision+1
            WHERE org_id=:org AND id=:sub
            """),
            dict(
                status="CANCELLED" if cancelled else "EXPIRED",
                org=org,
                sub=current["subscription_id"],
            ),
        )
        conn.execute(
            text("""
            UPDATE commerce.subscription_changes
            SET status=CASE WHEN kind='CANCEL' THEN 'APPLIED' ELSE 'BLOCKED' END
            WHERE org_id=:org AND subscription_id=:sub AND status='SCHEDULED'
              AND effective_at<=:now
            """),
            dict(org=org, sub=current["subscription_id"], now=now),
        )
        return True


def renew_paid_period(conn: Connection, org: UUID, order: UUID) -> UUID:
    """Apply a separately authorized, verified renewal at the protected boundary."""
    _require_transaction(conn, org)
    with conn.begin_nested():
        verified = _verified_order(conn, org, order, kind="RENEWAL")
        snapshot = verified["snapshot"]
        try:
            prior_id = UUID(str(snapshot["prior_period_id"]))
            version = UUID(str(snapshot["plan_version_id"]))
            price = UUID(str(snapshot["price_id"]))
        except KeyError, ValueError:
            raise LedgerConflict("Invalid renewal snapshot") from None
        prior = (
            conn.execute(
                text("""
            SELECT subscription_id,plan_version_id,price_id,charge_minor,currency
            FROM commerce.subscription_periods WHERE org_id=:org AND id=:id
            """),
                dict(org=org, id=order),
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
                raise LedgerConflict("Conflicting renewal replay")
            return UUID(str(prior["subscription_id"]))
        current = _latest(conn, org)
        now = _now(conn)
        start = current["ends_at"]
        if (
            current["period_id"] != prior_id
            or now < start
            or verified["billing_account_id"] != current["billing_account_id"]
            or verified["currency"] != current["currency"]
        ):
            raise LedgerConflict("Renewal must match elapsed paid period")
        changes = (
            conn.execute(
                text("""
            SELECT id,kind,target_plan_version_id,quote_snapshot FROM commerce.subscription_changes
            WHERE org_id=:org AND subscription_id=:sub AND status='SCHEDULED'
              AND effective_at<=:now FOR UPDATE
            """),
                dict(org=org, sub=current["subscription_id"], now=now),
            )
            .mappings()
            .all()
        )
        if len(changes) > 1 or any(c["kind"] == "CANCEL" for c in changes):
            raise LedgerConflict("Renewal cancelled or ambiguous")
        target = _target(conn, version, price, current["region"], current["currency"], start)
        if changes:
            change = changes[0]
            if (
                change["kind"] not in ("DOWNGRADE", "INTERVAL_CHANGE")
                or change["target_plan_version_id"] != version
                or _snapshot(change)["price_id"] != str(price)
            ):
                raise LedgerConflict("Renewal does not match authorized scheduled change")
        elif (
            target["plan_id"] != current["plan_id"]
            or target["billing_interval"] != current["billing_interval"]
        ):
            raise LedgerConflict("Unexpected plan or interval renewal")
        # Require exact locked target; coordinator validates authorized renewal amount/tax.
        entitlement = _entitlements(target["entitlements"])
        quota = entitlement.storage_quota_bytes
        store = _storage(conn, org)
        lower_quota = quota < _entitlements(current["entitlement_snapshot"]).storage_quota_bytes
        if (lower_quota or (changes and _snapshot(changes[0])["lower_paid"])) and store[
            "used_bytes"
        ] + store["reserved_bytes"] > quota:
            raise LedgerConflict("STORAGE_QUOTA_EXCEEDED")
        anchor = current["billing_anchor"].astimezone(UTC)
        start_utc = start.astimezone(UTC)
        offset = (start_utc.year - anchor.year) * 12 + start_utc.month - anchor.month
        if anchored_boundary(anchor, "MONTHLY", offset) != start_utc:
            raise LedgerConflict("Original anchor mismatch")
        months = {"MONTHLY": 1, "QUARTERLY": 3, "ANNUAL": 12}
        paid = months[target["billing_interval"]]
        allocation = months[target["allocation_frequency"]]
        end = anchored_boundary(anchor, "MONTHLY", offset + paid)
        if now >= end:
            raise LedgerConflict("Renewal period elapsed; reconcile capture")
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
                sub=current["subscription_id"],
                version=version,
                price=price,
                start=start,
                end=end,
                interval=target["billing_interval"],
                amount=verified["amount_minor"],
                currency=verified["currency"],
                entitlements=json.dumps(entitlement.model_dump(mode="json")),
            ),
        )
        for index in range(paid // allocation):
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
                    start=anchored_boundary(anchor, "MONTHLY", offset + index * allocation),
                    end=anchored_boundary(anchor, "MONTHLY", offset + (index + 1) * allocation),
                    units=target["allocation_units"],
                ),
            )
        conn.execute(
            text("""
            UPDATE assets.storage_usage SET quota_bytes=:quota,revision=revision+1 WHERE org_id=:org
            """),
            dict(org=org, quota=quota),
        )
        conn.execute(
            text("""
            UPDATE commerce.subscriptions SET status='ACTIVE',revision=revision+1
            WHERE org_id=:org AND id=:sub
            """),
            dict(org=org, sub=current["subscription_id"]),
        )
        if changes:
            conn.execute(
                text("""
                UPDATE commerce.subscription_changes SET status='APPLIED'
                WHERE org_id=:org AND id=:id
                """),
                dict(org=org, id=changes[0]["id"]),
            )
        return UUID(str(current["subscription_id"]))
