"""Internal verified-capture coordination; no external checkout or webhook route.

A trusted provider adapter must authenticate the raw event and resolve its exact
provider/order/attempt correlation. Order creation, tax, mandate authorization and
provider selection are separate prerequisites. The caller commits before ACK.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .coupons import redeem_coupon
from .ledger import LedgerConflict, _now, _wallet, issue_purchased_credits
from .subscription_lifecycle import renew_paid_period
from .subscription_service import activate_initial_paid_period, issue_current_subscription_cycle
from .upgrade_orders import activate_verified_upgrade


@dataclass(frozen=True)
class VerifiedCapture:
    provider_id: UUID
    event_id: str
    org_id: UUID
    order_id: UUID
    attempt_id: UUID
    provider_order_ref: str
    transaction_ref: str
    amount_minor: int
    currency: str


class CaptureVerifier(Protocol):
    """Trusted server-configured adapter; rejects all unauthenticated/noncapture events."""

    def verify(self, payload: bytes, signature: str) -> VerifiedCapture: ...


@dataclass(frozen=True)
class CaptureResult:
    payment_id: UUID
    disposition: Literal["FULFILLED", "RECONCILIATION_REQUIRED"]


def process_capture_webhook(
    conn: Connection, verifier: CaptureVerifier, payload: bytes, signature: str
) -> CaptureResult:
    """Verify before any business write. Do not expose this as a public HTTP handler."""
    evidence = verifier.verify(payload, signature)
    return _record_verified_capture(conn, evidence, hashlib.sha256(payload).hexdigest())


def _validate(evidence: VerifiedCapture) -> None:
    refs = (evidence.event_id, evidence.provider_order_ref, evidence.transaction_ref)
    if (
        any(not isinstance(ref, str) or not 0 < len(ref) <= 512 for ref in refs)
        or type(evidence.amount_minor) is not int
        or not 0 <= evidence.amount_minor <= 2**63 - 1
        or not re.fullmatch(r"[A-Z]{3}", evidence.currency)
    ):
        raise LedgerConflict("Invalid verified capture metadata")


def _dispatch(conn: Connection, org: UUID, order: UUID, kind: str) -> None:
    if kind in ("CREDIT_PACK", "CUSTOM_CREDITS"):
        issue_purchased_credits(conn, org, order)
    elif kind == "SUBSCRIPTION":
        activate_initial_paid_period(conn, org, order)
        issue_current_subscription_cycle(conn, org, order)
    elif kind == "RENEWAL":
        renew_paid_period(conn, org, order)
        issue_current_subscription_cycle(conn, org, order)
    elif kind == "UPGRADE":
        activate_verified_upgrade(conn, org, order)
    else:
        raise LedgerConflict("Unsupported purchase kind")


def _payment(conn: Connection, evidence: VerifiedCapture, processed: bool) -> tuple[UUID, bool]:
    """Global provider-transaction uniqueness, with exact tenant and attempt binding."""
    e = evidence
    params = dict(
        id=uuid7(),
        org=e.org_id,
        order=e.order_id,
        attempt=e.attempt_id,
        provider=e.provider_id,
        ref=e.transaction_ref,
        amount=e.amount_minor,
        currency=e.currency,
        now=_now(conn),
    )
    created = None
    if not processed:
        created = conn.execute(
            text("""
            INSERT INTO commerce.payment_transactions
            (id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,
             amount_minor,currency,verified_at)
            VALUES (:id,:org,:order,:attempt,:provider,:ref,:amount,:currency,:now)
            ON CONFLICT (provider_id,provider_transaction_ref) DO NOTHING RETURNING id
            """),
            params,
        ).scalar_one_or_none()
    row = (
        conn.execute(
            text("""
            SELECT id,org_id,order_id,attempt_id,amount_minor,currency
            FROM commerce.payment_transactions
            WHERE provider_id=:provider AND provider_transaction_ref=:ref
            """),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or row["org_id"] != e.org_id
        or row["order_id"] != e.order_id
        or row["attempt_id"] != e.attempt_id
        or row["amount_minor"] != e.amount_minor
        or row["currency"] != e.currency
    ):
        raise LedgerConflict("Conflicting provider transaction replay")
    return UUID(str(row["id"])), created is not None


def _reconcile(conn: Connection, e: VerifiedCapture, payment: UUID, reason: str) -> CaptureResult:
    # The wallet lock serializes reconciliation for the same tenant/payment.
    conn.execute(
        text("""
        INSERT INTO commerce.reconciliation_records
        (id,org_id,payment_id,status,reason,details)
        VALUES (:id,:org,:payment,'OPEN',:reason,CAST(:details AS jsonb))
        """),
        dict(
            id=uuid7(),
            org=e.org_id,
            payment=payment,
            reason=reason,
            details=json.dumps({"operation": "CAPTURE", "order_id": str(e.order_id)}),
        ),
    )
    return CaptureResult(payment, "RECONCILIATION_REQUIRED")


def _outcome(
    conn: Connection,
    e: VerifiedCapture,
    order: RowMapping,
    payment: UUID,
    created: bool,
) -> CaptureResult:
    existing = conn.execute(
        text("""
        SELECT payment_id FROM commerce.order_fulfillments
        WHERE org_id=:org AND order_id=:order
        """),
        dict(org=e.org_id, order=e.order_id),
    ).scalar_one_or_none()
    if existing == payment:
        if order["status"] != "FULFILLED":
            raise LedgerConflict("Fulfillment projection inconsistent")
        return CaptureResult(payment, "FULFILLED")
    prior = conn.execute(
        text("""
        SELECT id FROM commerce.reconciliation_records
        WHERE org_id=:org AND payment_id=:payment AND details->>'operation'='CAPTURE'
        LIMIT 1
        """),
        dict(org=e.org_id, payment=payment),
    ).scalar_one_or_none()
    if prior is not None:
        return CaptureResult(payment, "RECONCILIATION_REQUIRED")
    if not created:
        return _reconcile(conn, e, payment, "UNCLASSIFIED_PRIOR_CAPTURE")
    now = _now(conn)
    if order["attempt_status"] == "PENDING":
        # Preserve the fact of capture even if entitlement fulfillment is rejected.
        conn.execute(
            text("""
            UPDATE commerce.payment_attempts SET status='SUCCEEDED'
            WHERE org_id=:org AND id=:attempt
            """),
            dict(org=e.org_id, attempt=e.attempt_id),
        )
    if existing is not None or order["status"] == "FULFILLED":
        return _reconcile(conn, e, payment, "EXTRA_CAPTURE")
    if order["status"] == "PENDING" and now >= order["expires_at"]:
        conn.execute(
            text("""
            UPDATE commerce.purchase_orders SET status='EXPIRED'
            WHERE org_id=:org AND id=:order
            """),
            dict(org=e.org_id, order=e.order_id),
        )
        return _reconcile(conn, e, payment, "ORDER_EXPIRED")
    if order["status"] != "PENDING":
        return _reconcile(conn, e, payment, "ORDER_NOT_PENDING")
    if order["attempt_status"] != "PENDING":
        return _reconcile(conn, e, payment, "ATTEMPT_NOT_PENDING")
    if (
        e.amount_minor <= 0
        or order["amount_minor"] != e.amount_minor
        or order["currency"] != e.currency
    ):
        return _reconcile(conn, e, payment, "CAPTURE_AMOUNT_OR_CURRENCY_MISMATCH")
    try:
        with conn.begin_nested():
            conn.execute(
                text("""
                INSERT INTO commerce.order_fulfillments
                (org_id,order_id,payment_id,fulfilled_at,amount_minor,currency)
                VALUES (:org,:order,:payment,:now,:amount,:currency)
                """),
                dict(
                    org=e.org_id,
                    order=e.order_id,
                    payment=payment,
                    now=now,
                    amount=e.amount_minor,
                    currency=e.currency,
                ),
            )
            conn.execute(
                text("""
                UPDATE commerce.purchase_orders SET status='FULFILLED',fulfilled_at=:now
                WHERE org_id=:org AND id=:order
                """),
                dict(org=e.org_id, order=e.order_id, now=now),
            )
            redeem_coupon(conn, e.org_id, e.order_id, payment)
            _dispatch(conn, e.org_id, e.order_id, order["kind"])
    except LedgerConflict:
        # Domain rejection rolls back entitlement/fulfillment, not the verified capture.
        # Unexpected SQL/infrastructure errors propagate for transaction retry.
        return _reconcile(conn, e, payment, "FULFILLMENT_BLOCKED")
    return CaptureResult(payment, "FULFILLED")


def _record_verified_capture(
    conn: Connection, e: VerifiedCapture, payload_hash: str
) -> CaptureResult:
    _validate(e)
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, e.org_id)
        order = (
            conn.execute(
                text("""
                SELECT o.kind,o.status,o.amount_minor,o.currency,o.expires_at,
                       a.status AS attempt_status
                FROM commerce.purchase_orders o JOIN commerce.payment_attempts a
                  ON a.org_id=o.org_id AND a.order_id=o.id
                WHERE o.org_id=:org AND o.id=:order AND a.id=:attempt
                  AND a.provider_id=:provider AND a.provider_ref=:ref
                FOR UPDATE OF o,a
                """),
                dict(
                    org=e.org_id,
                    order=e.order_id,
                    attempt=e.attempt_id,
                    provider=e.provider_id,
                    ref=e.provider_order_ref,
                ),
            )
            .mappings()
            .one_or_none()
        )
        if order is None:
            raise LedgerConflict("Verified capture correlation required")
        params = dict(provider=e.provider_id, event=e.event_id, digest=payload_hash)
        conn.execute(
            text("""
            INSERT INTO commerce.payment_events
            (provider_id,provider_event_id,verified_at,event_type,payload_hash)
            VALUES (:provider,:event,clock_timestamp(),'CAPTURE_VERIFIED',:digest)
            ON CONFLICT (provider_id,provider_event_id) DO NOTHING
            """),
            params,
        )
        event = (
            conn.execute(
                text("""
                SELECT payload_hash,event_type,processed_at FROM commerce.payment_events
                WHERE provider_id=:provider AND provider_event_id=:event FOR UPDATE
                """),
                params,
            )
            .mappings()
            .one()
        )
        if event["payload_hash"] != payload_hash or event["event_type"] != "CAPTURE_VERIFIED":
            raise LedgerConflict("Conflicting provider event replay")
        payment, created = _payment(conn, e, event["processed_at"] is not None)
        result = _outcome(conn, e, order, payment, created)
        if event["processed_at"] is None:
            conn.execute(
                text("""
                UPDATE commerce.payment_events SET processed_at=clock_timestamp()
                WHERE provider_id=:provider AND provider_event_id=:event
                """),
                params,
            )
        return result
