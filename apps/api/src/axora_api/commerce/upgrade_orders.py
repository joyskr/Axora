"""Internal upgrade checkout binding; never contacts or activates a payment provider.

The caller owns the transaction, authorization, tax and order/payment verification.
This slice prepares one pending order from an approved quote and checks exact
fulfilled-order evidence and applies compatible verified upgrades atomically.
"""

import json
from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .ledger import LedgerConflict, _now
from .subscription_lifecycle import (
    _entitlements,
    _latest,
    _require_transaction,
    _snapshot,
    _storage,
    _target,
)
from .subscription_service import _verified_order, issue_current_subscription_cycle


def _locked_quote(
    conn: Connection, org: UUID, quote: UUID, now: datetime
) -> tuple[RowMapping, RowMapping, dict[str, object], datetime]:
    current = _latest(conn, org)
    row = (
        conn.execute(
            text("""
            SELECT id,kind,status,target_plan_version_id,effective_at,quote_snapshot
            FROM commerce.subscription_changes
            WHERE org_id=:org AND id=:id AND subscription_id=:sub FOR UPDATE
            """),
            dict(org=org, id=quote, sub=current["subscription_id"]),
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row["kind"] != "UPGRADE":
        raise LedgerConflict("Upgrade quote required")
    snapshot = _snapshot(row)
    try:
        expires = datetime.fromisoformat(str(snapshot["expires_at"]))
        cycle_id = UUID(str(snapshot["allocation_cycle_id"]))
    except KeyError, ValueError:
        raise LedgerConflict("Invalid upgrade quote") from None
    if (
        row["status"] not in ("REQUESTED", "PENDING_PAYMENT")
        or snapshot.get("id") != str(quote)
        or snapshot.get("period_id") != str(current["period_id"])
        or snapshot.get("base_plan_version_id") != str(current["plan_version_id"])
        or snapshot.get("base_price_id") != str(current["price_id"])
        or snapshot.get("currency") != current["currency"]
        or snapshot.get("effective_at") != row["effective_at"].isoformat()
        or current["status"] != "ACTIVE"
        or not current["starts_at"] <= now < current["ends_at"]
        or expires.tzinfo is None
        or not current["starts_at"] <= row["effective_at"] < expires <= current["ends_at"]
    ):
        raise LedgerConflict("Upgrade quote stale")
    cycle_end = conn.execute(
        text("""
        SELECT ends_at FROM commerce.allocation_cycles
        WHERE org_id=:org AND period_id=:period AND id=:cycle
          AND starts_at<=:now AND ends_at>:now FOR UPDATE
        """),
        dict(org=org, period=current["period_id"], cycle=cycle_id, now=now),
    ).scalar_one_or_none()
    if cycle_end is None or expires > cycle_end:
        raise LedgerConflict("Upgrade allocation cycle changed")
    if (
        conn.execute(
            text("""
            SELECT id FROM commerce.subscription_changes
            WHERE org_id=:org AND subscription_id=:sub AND id<>:quote
              AND status IN ('SCHEDULED','PENDING_PAYMENT') LIMIT 1
            """),
            dict(org=org, sub=current["subscription_id"], quote=quote),
        ).scalar_one_or_none()
        is not None
    ):
        raise LedgerConflict("Existing subscription change")
    return current, row, snapshot, expires


def _payment_snapshot(
    row: RowMapping, snapshot: dict[str, object], tax_minor: int
) -> tuple[dict[str, object], int]:
    net = snapshot.get("amount_minor")
    extra = snapshot.get("extra_credit_units")
    if (
        not isinstance(net, int)
        or isinstance(net, bool)
        or net <= 0
        or not isinstance(extra, int)
        or isinstance(extra, bool)
        or extra < 0
        or type(tax_minor) is not int
        or tax_minor < 0
        or net + tax_minor > 2**63 - 1
    ):
        raise LedgerConflict("Invalid or zero-charge upgrade; reconcile tax/proration")
    return (
        dict(
            quote_id=str(row["id"]),
            period_id=snapshot["period_id"],
            base_plan_version_id=snapshot["base_plan_version_id"],
            base_price_id=snapshot["base_price_id"],
            plan_version_id=str(row["target_plan_version_id"]),
            price_id=snapshot["price_id"],
            allocation_cycle_id=snapshot["allocation_cycle_id"],
            extra_credit_units=extra,
            pretax_minor=net,
            tax_minor=tax_minor,
            quote_expires_at=snapshot["expires_at"],
        ),
        net + tax_minor,
    )


def prepare_upgrade_order(conn: Connection, org: UUID, quote: UUID, *, tax_minor: int) -> UUID:
    """Bind a current quote to one pending UPGRADE order, without taking payment.

    Tax is a trusted coordinator input, not client input. Inclusive-price conversion,
    tax-rule provenance and mandate/checkout authorization remain production gates.
    Zero-charge upgrades and expired pending orders require separate reconciliation.
    """
    _require_transaction(conn, org)
    with conn.begin_nested():
        now = _now(conn)
        current, row, snapshot, expires = _locked_quote(conn, org, quote, now)
        if now >= expires:
            raise LedgerConflict("Upgrade quote expired")
        payment_snapshot, amount = _payment_snapshot(row, snapshot, tax_minor)
        if row["status"] == "PENDING_PAYMENT":
            prior = (
                conn.execute(
                    text("""
                    SELECT id,amount_minor,currency,expires_at,snapshot,status,billing_account_id
                    FROM commerce.purchase_orders WHERE org_id=:org
                      AND id=CAST(:id AS uuid) AND kind='UPGRADE' FOR UPDATE
                    """),
                    dict(org=org, id=snapshot.get("bound_order_id")),
                )
                .mappings()
                .one_or_none()
            )
            if (
                prior is None
                or prior["status"] != "PENDING"
                or snapshot.get("bound_tax_minor") != tax_minor
                or snapshot.get("bound_total_minor") != amount
                or prior["amount_minor"] != amount
                or prior["currency"] != current["currency"]
                or prior["expires_at"] != expires
                or prior["billing_account_id"] != current["billing_account_id"]
                or prior["snapshot"] != payment_snapshot
            ):
                raise LedgerConflict("Conflicting upgrade order replay")
            return UUID(str(prior["id"]))

        target = _target(
            conn,
            row["target_plan_version_id"],
            UUID(str(snapshot["price_id"])),
            current["region"],
            current["currency"],
            now,
        )
        if (
            target["billing_interval"] != current["billing_interval"]
            or target["allocation_frequency"] != current["allocation_frequency"]
            or target["allocation_units"] < current["allocation_units"]
            or target["amount_minor"] <= current["base_price"]
            or target["plan_id"] == current["plan_id"]
        ):
            raise LedgerConflict("Upgrade plan no longer eligible")
        order = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.purchase_orders
            (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
            VALUES (:id,:org,:billing,'UPGRADE','PENDING',:amount,:currency,
                    CAST(:snapshot AS jsonb),:expires)
            """),
            dict(
                id=order,
                org=org,
                billing=current["billing_account_id"],
                amount=amount,
                currency=current["currency"],
                snapshot=json.dumps(payment_snapshot),
                expires=expires,
            ),
        )
        snapshot["bound_order_id"] = str(order)
        snapshot["bound_tax_minor"] = tax_minor
        snapshot["bound_total_minor"] = amount
        conn.execute(
            text("""
            UPDATE commerce.subscription_changes
            SET status='PENDING_PAYMENT',quote_snapshot=CAST(:snapshot AS jsonb)
            WHERE org_id=:org AND id=:quote
            """),
            dict(org=org, quote=quote, snapshot=json.dumps(snapshot)),
        )
        return order


def require_verified_upgrade_order(conn: Connection, org: UUID, order: UUID) -> UUID:
    """Validate payment evidence under the wallet lock for a future atomic activation.

    Requires the same order, exact locked charge/snapshot, valid capture timestamp,
    and unchanged current subscription and allocation cycle. Does not grant credits.
    Stale, excess or otherwise incompatible captures need financial reconciliation.
    """
    _require_transaction(conn, org)
    with conn.begin_nested():
        verified = _verified_order(conn, org, order, kind="UPGRADE")
        evidence = verified["snapshot"]
        try:
            quote = UUID(str(evidence["quote_id"]))
            tax_minor = evidence["tax_minor"]
        except KeyError, ValueError:
            raise LedgerConflict("Invalid locked upgrade order") from None
        now = _now(conn)
        current, row, snapshot, expires = _locked_quote(conn, org, quote, now)
        expected, amount = _payment_snapshot(row, snapshot, tax_minor)
        if (
            row["status"] != "PENDING_PAYMENT"
            or snapshot.get("bound_order_id") != str(order)
            or snapshot.get("bound_tax_minor") != tax_minor
            or snapshot.get("bound_total_minor") != amount
            or verified["billing_account_id"] != current["billing_account_id"]
            or verified["currency"] != current["currency"]
            or verified["amount_minor"] != amount
            or evidence != expected
            or not row["effective_at"] <= verified["fulfilled_at"] < expires
            or verified["fulfilled_at"] > now
        ):
            raise LedgerConflict("Upgrade payment evidence does not match quote")
        return quote


def activate_verified_upgrade(conn: Connection, org: UUID, order: UUID) -> UUID:
    """Apply verified compatible upgrade and its current-cycle credit grant once.

    The original paid period and cycle rows are not rewritten. The applied change
    carries the immutable entitlement/price overlay and funding provenance.
    Provider verification, authorization and tax remain coordinator prerequisites.
    """
    _require_transaction(conn, org)
    with conn.begin_nested():
        verified = _verified_order(conn, org, order, kind="UPGRADE")
        evidence = verified["snapshot"]
        try:
            quote = UUID(str(evidence["quote_id"]))
        except KeyError, ValueError:
            raise LedgerConflict("Invalid locked upgrade order") from None
        prior = (
            conn.execute(
                text("""
                SELECT id,target_plan_version_id,quote_snapshot
                FROM commerce.subscription_changes
                WHERE org_id=:org AND id=:quote AND kind='UPGRADE' AND status='APPLIED'
                FOR UPDATE
                """),
                dict(org=org, quote=quote),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            snapshot = _snapshot(prior)
            expected, amount = _payment_snapshot(prior, snapshot, evidence["tax_minor"])
            if (
                snapshot.get("bound_order_id") != str(order)
                or snapshot.get("bound_total_minor") != amount
                or snapshot.get("applied_payment_id") != str(verified["payment_id"])
                or verified["amount_minor"] != amount
                or verified["currency"] != snapshot.get("currency")
                or expected != evidence
            ):
                raise LedgerConflict("Conflicting upgrade activation replay")
            return quote

        require_verified_upgrade_order(conn, org, order)
        now = _now(conn)
        current, row, snapshot, _ = _locked_quote(conn, org, quote, now)
        target = _target(
            conn,
            row["target_plan_version_id"],
            UUID(str(snapshot["price_id"])),
            current["region"],
            current["currency"],
            row["effective_at"],
        )
        if (
            target["billing_interval"] != current["billing_interval"]
            or target["allocation_frequency"] != current["allocation_frequency"]
            or target["allocation_units"] < current["allocation_units"]
            or target["amount_minor"] <= current["base_price"]
            or target["plan_id"] == current["plan_id"]
        ):
            raise LedgerConflict("Incompatible upgrade activation; reconcile capture")
        entitlement = _entitlements(target["entitlements"])
        quota = entitlement.storage_quota_bytes
        old_quota = _entitlements(current["entitlement_snapshot"]).storage_quota_bytes
        storage = _storage(conn, org)
        if quota < old_quota and storage["used_bytes"] + storage["reserved_bytes"] > quota:
            raise LedgerConflict("STORAGE_QUOTA_EXCEEDED")

        snapshot.update(
            applied_at=now.isoformat(),
            applied_payment_id=str(verified["payment_id"]),
            applied_entitlements=entitlement.model_dump(mode="json"),
            full_increment_units=target["allocation_units"] - current["allocation_units"],
        )
        conn.execute(
            text("""
            UPDATE commerce.subscription_changes SET status='APPLIED',
                quote_snapshot=CAST(:snapshot AS jsonb)
            WHERE org_id=:org AND id=:quote
            """),
            dict(org=org, quote=quote, snapshot=json.dumps(snapshot)),
        )
        conn.execute(
            text("""
            UPDATE assets.storage_usage SET quota_bytes=:quota,revision=revision+1
            WHERE org_id=:org
            """),
            dict(org=org, quota=quota),
        )
        # An old mandate cannot silently authorize the new renewal rate.
        conn.execute(
            text("""
            UPDATE commerce.subscriptions SET auto_renew=false,revision=revision+1
            WHERE org_id=:org AND id=:sub
            """),
            dict(org=org, sub=current["subscription_id"]),
        )
        issue_current_subscription_cycle(conn, org, current["period_id"])
        return quote
