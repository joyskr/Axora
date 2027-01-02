"""Internal catalog-order and checkout preparation; no provider calls or HTTP routes.

The trusted server supplies reviewed tax evidence and expiry, never client prices,
tax rates or provider references. External submission requires commit-before-send
and provider-specific idempotency/reconciliation, which are not activated here.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .ledger import LedgerConflict, _now, _wallet
from .subscription_lifecycle import _entitlements, _storage, _target


@dataclass(frozen=True)
class TaxAssessment:
    rule_id: UUID
    currency: str
    inclusive: bool
    net_minor: int
    tax_minor: int


def _authorize(conn: Connection, org: UUID, actor: UUID) -> None:
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    _wallet(conn, org)
    allowed = conn.execute(
        text("""
        SELECT o.id FROM iam.organizations o
        JOIN iam.organization_members m ON m.org_id=o.id
        JOIN iam.users u ON u.id=m.user_id
        WHERE o.id=:org AND o.kind='PERSONAL' AND o.status='ACTIVE'
          AND o.owner_user_id=:actor AND u.id=:actor AND u.status='ACTIVE'
          AND m.active AND m.role='OWNER'
        FOR SHARE OF o,m,u
        """),
        dict(org=org, actor=actor),
    ).scalar_one_or_none()
    if allowed is None:
        raise LedgerConflict("Active owner required")


def _claim(
    conn: Connection, org: UUID, actor: UUID, operation: str, key: str, request: list[str]
) -> tuple[dict[str, str], UUID | None]:
    if not 8 <= len(key) <= 128:
        raise LedgerConflict("Invalid idempotency key")
    params = dict(
        scope=f"organization:{org}:actor:{actor}",
        operation=operation,
        key=key,
        digest=hashlib.sha256(json.dumps(request).encode()).hexdigest(),
    )
    inserted = conn.execute(
        text("""
        INSERT INTO ops.idempotency_records(scope,operation,key,request_hash,expires_at)
        VALUES (:scope,:operation,:key,:digest,clock_timestamp()+interval '24 hours')
        ON CONFLICT (scope,operation,key) DO NOTHING RETURNING key
        """),
        params,
    ).scalar_one_or_none()
    if inserted is not None:
        return params, None
    row = (
        conn.execute(
            text("""
            SELECT request_hash,resource_id,response_status,expires_at
            FROM ops.idempotency_records
            WHERE scope=:scope AND operation=:operation AND key=:key FOR UPDATE
            """),
            params,
        )
        .mappings()
        .one()
    )
    if (
        row["request_hash"] != params["digest"]
        or row["expires_at"] <= _now(conn)
        or row["response_status"] != 201
        or row["resource_id"] is None
    ):
        raise LedgerConflict("Conflicting or expired idempotency key")
    return params, UUID(str(row["resource_id"]))


def _complete(conn: Connection, params: dict[str, str], resource: UUID) -> None:
    conn.execute(
        text("""
        UPDATE ops.idempotency_records SET resource_id=:resource,response_status=201
        WHERE scope=:scope AND operation=:operation AND key=:key
        """),
        {**params, "resource": resource},
    )


def _order(conn: Connection, org: UUID, order: UUID) -> RowMapping:
    row = (
        conn.execute(
            text("""
            SELECT id,kind,status,amount_minor,currency,expires_at,snapshot
            FROM commerce.purchase_orders WHERE org_id=:org AND id=:order FOR UPDATE
            """),
            dict(org=org, order=order),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Purchase order unavailable")
    return row


def _tax(
    conn: Connection,
    evidence: TaxAssessment,
    amount: int,
    currency: str,
    now: datetime,
    inclusive: bool | None,
) -> tuple[int, dict[str, object]]:
    # Jurisdiction mapping and rate calculation belong to the reviewed tax resolver.
    # No default rate or implicit inclusive/exclusive pack pricing is assumed.
    total = evidence.net_minor + evidence.tax_minor
    if (
        evidence.currency != currency
        or type(evidence.inclusive) is not bool
        or (inclusive is not None and inclusive != evidence.inclusive)
        or type(evidence.net_minor) is not int
        or type(evidence.tax_minor) is not int
        or not 0 <= evidence.net_minor <= 2**63 - 1
        or not 0 <= evidence.tax_minor <= 2**63 - 1
        or not 0 < total <= 2**63 - 1
        or amount != (total if evidence.inclusive else evidence.net_minor)
    ):
        raise LedgerConflict("Tax assessment does not match catalog price")
    rule = conn.execute(
        text("""
        SELECT id FROM commerce.tax_rules r WHERE r.id=:id AND r.status='PUBLISHED'
          AND r.effective_at<=:now AND NOT EXISTS (
            SELECT 1 FROM commerce.tax_rules newer
            WHERE newer.jurisdiction=r.jurisdiction
              AND newer.status IN ('PUBLISHED','ARCHIVED') AND newer.effective_at<=:now
              AND (newer.effective_at,newer.version)>(r.effective_at,r.version)
          )
        """),
        dict(id=evidence.rule_id, now=now),
    ).scalar_one_or_none()
    if rule is None:
        raise LedgerConflict("Published tax rule required")
    return total, dict(
        tax_rule_id=str(rule),
        tax_inclusive=evidence.inclusive,
        net_minor=evidence.net_minor,
        tax_minor=evidence.tax_minor,
    )


def create_catalog_order(
    conn: Connection,
    org: UUID,
    actor: UUID,
    key: str,
    kind: Literal["SUBSCRIPTION", "CREDIT_PACK"],
    selection: UUID,
    tax: TaxAssessment,
    expires_at: datetime,
) -> UUID:
    """Lock an eligible current catalog price/pack. Never accept a client amount."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _authorize(conn, org, actor)
        params, prior = _claim(conn, org, actor, "catalogOrder", key, [kind, str(selection)])
        if prior is not None:
            _order(conn, org, prior)
            return prior
        now = _now(conn)
        if expires_at.tzinfo is None or not now < expires_at:
            raise LedgerConflict("Future order expiry required")
        account = (
            conn.execute(
                text("SELECT id,region,currency FROM commerce.billing_accounts WHERE org_id=:org"),
                dict(org=org),
            )
            .mappings()
            .one_or_none()
        )
        if account is None:
            raise LedgerConflict("Billing account unavailable")
        snapshot: dict[str, object] = {"authorized_actor": str(actor)}
        inclusive: bool | None = None
        if kind == "SUBSCRIPTION":
            version = conn.execute(
                text("SELECT plan_version_id FROM commerce.plan_prices WHERE id=:price"),
                dict(price=selection),
            ).scalar_one_or_none()
            if version is None:
                raise LedgerConflict("Catalog price unavailable")
            target = _target(conn, version, selection, account["region"], account["currency"], now)
            active = conn.execute(
                text("""
                SELECT id FROM commerce.subscriptions WHERE org_id=:org
                AND status IN ('PENDING','ACTIVE','PAST_DUE') LIMIT 1
                """),
                dict(org=org),
            ).scalar_one_or_none()
            pending = conn.execute(
                text("""
                SELECT id FROM commerce.purchase_orders WHERE org_id=:org
                AND kind='SUBSCRIPTION' AND status='PENDING' AND expires_at>:now LIMIT 1
                """),
                dict(org=org, now=now),
            ).scalar_one_or_none()
            if active is not None or pending is not None:
                raise LedgerConflict("Conflicting subscription or pending purchase")
            quota = _entitlements(target["entitlements"]).storage_quota_bytes
            storage = _storage(conn, org)
            if storage["used_bytes"] + storage["reserved_bytes"] > quota:
                raise LedgerConflict("STORAGE_QUOTA_EXCEEDED")
            inclusive = conn.execute(
                text("SELECT tax_inclusive FROM commerce.plan_prices WHERE id=:price"),
                dict(price=selection),
            ).scalar_one()
            amount = target["amount_minor"]
            snapshot.update(plan_version_id=str(version), price_id=str(selection))
        elif kind == "CREDIT_PACK":
            pack = (
                conn.execute(
                    text("""
                    SELECT v.credit_units,v.amount_minor FROM commerce.credit_pack_versions v
                    JOIN commerce.credit_packs p ON p.id=v.pack_id
                    WHERE v.id=:version AND p.archived_at IS NULL AND v.status='PUBLISHED'
                      AND v.region=:region AND v.currency=:currency AND v.effective_at<=:now
                      AND NOT EXISTS (
                        SELECT 1 FROM commerce.credit_pack_versions newer
                        WHERE newer.pack_id=v.pack_id AND newer.region=v.region
                          AND newer.currency=v.currency AND newer.effective_at<=:now
                          AND newer.status IN ('PUBLISHED','ARCHIVED')
                          AND (newer.effective_at,newer.version)>(v.effective_at,v.version)
                      )
                    """),
                    dict(
                        version=selection,
                        region=account["region"],
                        currency=account["currency"],
                        now=now,
                    ),
                )
                .mappings()
                .one_or_none()
            )
            if pack is None:
                raise LedgerConflict("Catalog pack unavailable")
            amount = pack["amount_minor"]
            snapshot.update(pack_version_id=str(selection), credit_units=pack["credit_units"])
        else:
            raise LedgerConflict("Purchase kind requires separate approved pricing")
        total, tax_snapshot = _tax(conn, tax, amount, account["currency"], now, inclusive)
        snapshot.update(tax_snapshot)
        snapshot["catalog_amount_minor"] = amount
        order = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.purchase_orders
            (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
            VALUES (:id,:org,:billing,:kind,'PENDING',:total,:currency,
                    CAST(:snapshot AS jsonb),:expires)
            """),
            dict(
                id=order,
                org=org,
                billing=account["id"],
                kind=kind,
                total=total,
                currency=account["currency"],
                snapshot=json.dumps(snapshot),
                expires=expires_at,
            ),
        )
        _complete(conn, params, order)
        return order


def prepare_checkout(
    conn: Connection,
    org: UUID,
    actor: UUID,
    key: str,
    order: UUID,
    provider: UUID,
    authorized_total: int,
    authorized_currency: str,
) -> UUID:
    """Reserve one local attempt before any remote submission; never calls a provider."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _authorize(conn, org, actor)
        row = _order(conn, org, order)
        if (
            row["amount_minor"] != authorized_total
            or row["currency"] != authorized_currency
            or authorized_total <= 0
        ):
            raise LedgerConflict("Checkout amount differs from authorized order")
        if (
            row["status"] != "PENDING"
            or row["expires_at"] <= _now(conn)
            or row["kind"] not in ("SUBSCRIPTION", "CREDIT_PACK")
            or not isinstance(row["snapshot"], dict)
            or row["snapshot"].get("authorized_actor") != str(actor)
        ):
            raise LedgerConflict("Order not eligible for checkout")
        enabled = conn.execute(
            text("SELECT id FROM commerce.payment_providers WHERE id=:id AND enabled"),
            dict(id=provider),
        ).scalar_one_or_none()
        if enabled is None:
            raise LedgerConflict("Payment provider unavailable")
        params, prior = _claim(
            conn,
            org,
            actor,
            "prepareCheckout",
            key,
            [str(order), str(provider), str(authorized_total), authorized_currency],
        )
        if prior is not None:
            found = conn.execute(
                text("""
                SELECT id FROM commerce.payment_attempts WHERE org_id=:org AND order_id=:order
                AND provider_id=:provider AND id=:attempt AND status IN ('CREATED','PENDING')
                """),
                dict(org=org, order=order, provider=provider, attempt=prior),
            ).scalar_one_or_none()
            if found is None:
                raise LedgerConflict("Checkout replay unavailable")
            return prior
        blocked = conn.execute(
            text("""
            SELECT id FROM commerce.payment_attempts a WHERE a.org_id=:org
              AND a.order_id=:order AND (
                a.status IN ('CREATED','PENDING','SUCCEEDED') OR EXISTS (
                  SELECT 1 FROM commerce.payment_transactions p
                  WHERE p.org_id=a.org_id AND p.attempt_id=a.id
                )
              ) LIMIT 1
            """),
            dict(org=org, order=order),
        ).scalar_one_or_none()
        if blocked is not None:
            raise LedgerConflict("Checkout already active or capture requires reconciliation")
        attempt = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.payment_attempts(id,org_id,order_id,provider_id,status)
            VALUES (:id,:org,:order,:provider,'CREATED')
            """),
            dict(id=attempt, org=org, order=order, provider=provider),
        )
        _complete(conn, params, attempt)
        return attempt


def bind_provider_checkout(
    conn: Connection,
    org: UUID,
    order: UUID,
    attempt: UUID,
    provider: UUID,
    provider_ref: str,
    amount_minor: int,
    currency: str,
) -> None:
    """Persist a trusted adapter's verified checkout correlation, not client input.

    A late response is retained for capture reconciliation, not reactivated.
    """
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        row = _order(conn, org, order)
        if not 0 < len(provider_ref) <= 512 or (
            row["amount_minor"] != amount_minor or row["currency"] != currency
        ):
            raise LedgerConflict("Provider checkout evidence mismatch")
        a = (
            conn.execute(
                text("""
                SELECT status,provider_ref FROM commerce.payment_attempts
                WHERE org_id=:org AND order_id=:order AND id=:attempt AND provider_id=:provider
                FOR UPDATE
                """),
                dict(org=org, order=order, attempt=attempt, provider=provider),
            )
            .mappings()
            .one_or_none()
        )
        if a is None:
            raise LedgerConflict("Provider checkout attempt unavailable")
        if a["provider_ref"] == provider_ref and a["status"] != "CREATED":
            return
        if a["status"] != "CREATED" or a["provider_ref"] is not None:
            raise LedgerConflict("Conflicting provider checkout replay")
        enabled = conn.execute(
            text("SELECT enabled FROM commerce.payment_providers WHERE id=:id"),
            dict(id=provider),
        ).scalar_one()
        status = (
            "PENDING"
            if enabled and row["status"] == "PENDING" and row["expires_at"] > _now(conn)
            else "EXPIRED"
        )
        bound = conn.execute(
            text("""
            UPDATE commerce.payment_attempts SET provider_ref=:ref,status=:status
            WHERE org_id=:org AND id=:attempt RETURNING id
            """),
            dict(org=org, attempt=attempt, ref=provider_ref, status=status),
        ).scalar_one()
        if bound != attempt:
            raise LedgerConflict("Provider checkout binding failed")
