"""Internal capture-exception reconciliation and full unfulfilled-payment refund.

No HTTP routes, provider submission, real monetary refund or production write grants.
Funded-payment reversals, partial refunds and disputes require separate ledger handling.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from ..identity.access_tokens import AccessClaims
from ..identity.rbac import require_permission
from .ledger import LedgerConflict, _now, _wallet
from .purchase_orders import _claim, _complete


@dataclass(frozen=True)
class VerifiedRefund:
    provider_id: UUID
    event_id: str
    org_id: UUID
    refund_id: UUID
    payment_id: UUID
    transaction_ref: str
    refund_ref: str
    amount_minor: int
    currency: str


class RefundVerifier(Protocol):
    """Trusted adapter verifies final successful reversal and exact provider correlation."""

    def verify(self, payload: bytes, signature: str) -> VerifiedRefund: ...


def _finance(conn: Connection, claims: AccessClaims, permission: str, reason: str) -> None:
    if claims.expires_at <= _now(conn):
        raise LedgerConflict("Expired finance authorization")
    require_permission(conn, claims, permission)
    if not isinstance(reason, str) or not 0 < len(reason.strip()) <= 1000 or len(reason) > 1000:
        raise LedgerConflict("Auditable reason required")


def _case(conn: Connection, org: UUID, case: UUID) -> RowMapping:
    row = (
        conn.execute(
            text("""
            SELECT r.id,r.payment_id,r.status,r.reason,r.details,r.resolved_at,
                   p.provider_id,p.provider_transaction_ref,p.amount_minor,p.currency,p.order_id
            FROM commerce.reconciliation_records r JOIN commerce.payment_transactions p
              ON p.org_id=r.org_id AND p.id=r.payment_id
            WHERE r.org_id=:org AND r.id=:case AND r.details->>'operation'='CAPTURE'
            FOR UPDATE OF r
            """),
            dict(org=org, case=case),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Capture reconciliation unavailable")
    return row


def _unfunded(conn: Connection, org: UUID, payment: UUID) -> None:
    blocked = conn.execute(
        text("""
        SELECT EXISTS(
          SELECT 1 FROM commerce.order_fulfillments WHERE org_id=:org AND payment_id=:payment
          UNION ALL
          SELECT 1 FROM commerce.credit_allocations WHERE org_id=:org AND payment_id=:payment
          UNION ALL
          SELECT 1 FROM commerce.chargebacks WHERE org_id=:org AND payment_id=:payment
        )
        """),
        dict(org=org, payment=payment),
    ).scalar_one()
    if blocked:
        raise LedgerConflict("Funded or disputed payment requires separate reconciliation")


def _refunds(conn: Connection, org: UUID, payment: UUID) -> list[RowMapping]:
    return list(
        conn.execute(
            text("""
            SELECT id,status,amount_minor,currency,approved_by,provider_ref
            FROM commerce.refunds WHERE org_id=:org AND payment_id=:payment FOR UPDATE
            """),
            dict(org=org, payment=payment),
        ).mappings()
    )


def _audit(
    conn: Connection,
    org: UUID,
    actor: UUID | None,
    case: UUID,
    action: str,
    reason: str,
    metadata: dict[str, str],
) -> None:
    conn.execute(
        text("""
        INSERT INTO ops.audit_logs
        (id,org_id,actor_user_id,actor_service,action,target_type,target_id,reason,
         request_id,metadata)
        VALUES (:id,:org,:actor,:service,:action,'RECONCILIATION',:case,:reason,:request,
                CAST(:metadata AS jsonb))
        """),
        dict(
            id=uuid7(),
            org=org,
            actor=actor,
            service="commerce_reconciliation" if actor is None else None,
            action=action,
            case=case,
            reason=reason,
            request=uuid7(),
            metadata=json.dumps(metadata),
        ),
    )


def _resolve(conn: Connection, org: UUID, row: RowMapping, resolution: dict[str, str]) -> None:
    if row["status"] not in ("OPEN", "UNDER_REVIEW") or row["resolved_at"] is not None:
        raise LedgerConflict("Reconciliation already resolved")
    conn.execute(
        text("""
        UPDATE commerce.reconciliation_records SET status='RESOLVED',
          resolved_at=clock_timestamp(),details=details||CAST(:details AS jsonb)
        WHERE org_id=:org AND id=:case
        """),
        dict(org=org, case=row["id"], details=json.dumps({"resolution": resolution})),
    )


def close_zero_capture(
    conn: Connection, org: UUID, claims: AccessClaims, case: UUID, key: str, reason: str
) -> UUID:
    """Resolve an authenticated zero-value capture without moving money or credits."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        _finance(conn, claims, "finance.reconciliation.resolve", reason)
        row = _case(conn, org, case)
        params, prior = _claim(
            conn, org, claims.user_id, "closeZeroCapture", key, [str(case), reason]
        )
        if prior is not None:
            return prior
        _unfunded(conn, org, row["payment_id"])
        if row["amount_minor"] != 0 or _refunds(conn, org, row["payment_id"]):
            raise LedgerConflict("Only zero-value captures may close without financial evidence")
        resolution = {"kind": "ZERO_CAPTURE", "actor_id": str(claims.user_id)}
        _resolve(conn, org, row, resolution)
        _audit(conn, org, claims.user_id, case, "CAPTURE_ZERO_RESOLVED", reason, resolution)
        _complete(conn, params, case)
        return case


def request_exception_refund(
    conn: Connection, org: UUID, claims: AccessClaims, case: UUID, key: str, reason: str
) -> UUID:
    """Request only the full original unfulfilled verified capture amount and currency."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        _finance(conn, claims, "finance.refunds.request", reason)
        row = _case(conn, org, case)
        params, prior = _claim(
            conn, org, claims.user_id, "requestCaptureRefund", key, [str(case), reason]
        )
        if prior is not None:
            return prior
        _unfunded(conn, org, row["payment_id"])
        if (
            row["status"] != "OPEN"
            or row["resolved_at"] is not None
            or row["amount_minor"] <= 0
            or _refunds(conn, org, row["payment_id"])
        ):
            raise LedgerConflict("Capture refund unavailable or already requested")
        codes = {
            "EXTRA_CAPTURE": "DUPLICATE_PAYMENT",
            "FULFILLMENT_BLOCKED": "UNDELIVERED_SERVICE",
            "ORDER_EXPIRED": "PAYMENT_ERROR",
            "ORDER_NOT_PENDING": "PAYMENT_ERROR",
            "ATTEMPT_NOT_PENDING": "PAYMENT_ERROR",
            "CAPTURE_AMOUNT_OR_CURRENCY_MISMATCH": "PAYMENT_ERROR",
        }
        code = codes.get(row["reason"])
        if code is None:
            raise LedgerConflict("Unclassified capture requires manual investigation")
        refund = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.refunds
            (id,org_id,payment_id,amount_minor,currency,reason_code,reason_detail,status)
            VALUES (:id,:org,:payment,:amount,:currency,:code,:reason,'REQUESTED')
            """),
            dict(
                id=refund,
                org=org,
                payment=row["payment_id"],
                amount=row["amount_minor"],
                currency=row["currency"],
                code=code,
                reason=reason,
            ),
        )
        conn.execute(
            text("""
            UPDATE commerce.reconciliation_records SET status='UNDER_REVIEW',
              details=details||CAST(:details AS jsonb) WHERE org_id=:org AND id=:case
            """),
            dict(org=org, case=case, details=json.dumps({"refund_id": str(refund)})),
        )
        _audit(
            conn,
            org,
            claims.user_id,
            case,
            "CAPTURE_REFUND_REQUESTED",
            reason,
            {"refund_id": str(refund), "reason_code": code},
        )
        _complete(conn, params, refund)
        return refund


def _bound_refund(conn: Connection, org: UUID, row: RowMapping, refund: UUID) -> RowMapping:
    refunds = _refunds(conn, org, row["payment_id"])
    if (
        len(refunds) != 1
        or refunds[0]["id"] != refund
        or row["details"].get("refund_id") != str(refund)
        or refunds[0]["amount_minor"] != row["amount_minor"]
        or refunds[0]["currency"] != row["currency"]
    ):
        raise LedgerConflict("Refund does not match original capture exception")
    return refunds[0]


def approve_exception_refund(
    conn: Connection,
    org: UUID,
    claims: AccessClaims,
    case: UUID,
    refund: UUID,
    key: str,
    reason: str,
) -> UUID:
    """Review and approve a requested exception; approval does not submit money."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        _finance(conn, claims, "finance.refunds.approve", reason)
        row = _case(conn, org, case)
        params, prior = _claim(
            conn, org, claims.user_id, "approveCaptureRefund", key, [str(case), str(refund), reason]
        )
        if prior is not None:
            return prior
        _unfunded(conn, org, row["payment_id"])
        bound = _bound_refund(conn, org, row, refund)
        if row["status"] != "UNDER_REVIEW" or bound["status"] != "REQUESTED":
            raise LedgerConflict("Refund not awaiting approval")
        conn.execute(
            text("""
            UPDATE commerce.refunds SET status='UNDER_REVIEW'
            WHERE org_id=:org AND id=:refund AND status='REQUESTED'
            """),
            dict(org=org, refund=refund),
        )
        conn.execute(
            text("""
            UPDATE commerce.refunds SET status='APPROVED',approved_by=:actor
            WHERE org_id=:org AND id=:refund AND status='UNDER_REVIEW'
            """),
            dict(org=org, refund=refund, actor=claims.user_id),
        )
        _audit(
            conn,
            org,
            claims.user_id,
            case,
            "CAPTURE_REFUND_APPROVED",
            reason,
            {"refund_id": str(refund)},
        )
        _complete(conn, params, refund)
        return refund


def prepare_refund_submission(conn: Connection, org: UUID, case: UUID, refund: UUID) -> UUID:
    """Reserve stable refund ID before adapter submission. No actual provider call."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        row = _case(conn, org, case)
        _unfunded(conn, org, row["payment_id"])
        bound = _bound_refund(conn, org, row, refund)
        if (
            row["status"] != "UNDER_REVIEW"
            or bound["status"] not in ("APPROVED", "PROCESSING")
            or bound["approved_by"] is None
            or bound["provider_ref"] is not None
        ):
            raise LedgerConflict("Approved unresolved refund required")
        if bound["status"] == "APPROVED":
            conn.execute(
                text("""UPDATE commerce.refunds SET status='PROCESSING'
                WHERE org_id=:org AND id=:id"""),
                dict(org=org, id=refund),
            )
            _audit(
                conn,
                org,
                None,
                case,
                "CAPTURE_REFUND_PREPARED",
                "Local reservation only",
                {"refund_id": str(refund)},
            )
        return refund


def process_refund_webhook(
    conn: Connection, verifier: RefundVerifier, payload: bytes, signature: str
) -> UUID:
    """Record a trusted full refund success and close only its matching exception."""
    e = verifier.verify(payload, signature)
    if (
        type(e.amount_minor) is not int
        or not 0 < e.amount_minor <= 2**63 - 1
        or any(
            not isinstance(ref, str) or not 0 < len(ref) <= 512
            for ref in (e.event_id, e.transaction_ref, e.refund_ref)
        )
    ):
        raise LedgerConflict("Invalid verified refund evidence")
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, e.org_id)
        case = conn.execute(
            text("""
            SELECT id FROM commerce.reconciliation_records
            WHERE org_id=:org AND payment_id=:payment AND details->>'operation'='CAPTURE'
              AND details->>'refund_id'=:refund
            """),
            dict(org=e.org_id, payment=e.payment_id, refund=str(e.refund_id)),
        ).scalar_one_or_none()
        if case is None:
            raise LedgerConflict("Verified refund correlation required")
        row = _case(conn, e.org_id, case)
        _unfunded(conn, e.org_id, e.payment_id)
        bound = _bound_refund(conn, e.org_id, row, e.refund_id)
        if (
            row["provider_id"] != e.provider_id
            or row["provider_transaction_ref"] != e.transaction_ref
            or row["amount_minor"] != e.amount_minor
            or row["currency"] != e.currency
        ):
            raise LedgerConflict("Refund evidence differs from original capture")
        # Global provider/ref lock prevents duplicate reversal identity across tenants.
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:identity,0))"),
            dict(identity=f"refund:{e.provider_id}:{e.refund_ref}"),
        )
        duplicate = conn.execute(
            text("""
            SELECT r.id FROM commerce.refunds r JOIN commerce.payment_transactions p
              ON p.org_id=r.org_id AND p.id=r.payment_id
            WHERE p.provider_id=:provider AND r.provider_ref=:ref AND r.id<>:refund
            LIMIT 1
            """),
            dict(provider=e.provider_id, ref=e.refund_ref, refund=e.refund_id),
        ).scalar_one_or_none()
        if duplicate is not None:
            raise LedgerConflict("Conflicting provider refund reference")
        event_params = dict(
            provider=e.provider_id, event=e.event_id, digest=hashlib.sha256(payload).hexdigest()
        )
        conn.execute(
            text("""
            INSERT INTO commerce.payment_events
            (provider_id,provider_event_id,verified_at,event_type,payload_hash)
            VALUES (:provider,:event,clock_timestamp(),'REFUND_VERIFIED',:digest)
            ON CONFLICT (provider_id,provider_event_id) DO NOTHING
            """),
            event_params,
        )
        event = (
            conn.execute(
                text("""
                SELECT payload_hash,event_type,processed_at FROM commerce.payment_events
                WHERE provider_id=:provider AND provider_event_id=:event FOR UPDATE
                """),
                event_params,
            )
            .mappings()
            .one()
        )
        if (
            event["payload_hash"] != event_params["digest"]
            or event["event_type"] != "REFUND_VERIFIED"
        ):
            raise LedgerConflict("Conflicting verified refund event")
        if bound["status"] == "COMPLETED":
            if (
                bound["provider_ref"] != e.refund_ref
                or row["status"] != "RESOLVED"
                or row["details"].get("resolution")
                != {"kind": "FULL_UNFUNDED_REFUND", "refund_id": str(e.refund_id)}
            ):
                raise LedgerConflict("Conflicting completed refund")
        else:
            if (
                bound["status"] != "PROCESSING"
                or bound["provider_ref"] is not None
                or bound["approved_by"] is None
                or row["status"] != "UNDER_REVIEW"
                or event["processed_at"] is not None
            ):
                raise LedgerConflict("Refund not prepared for verified completion")
            conn.execute(
                text("""
                UPDATE commerce.refunds SET status='COMPLETED',provider_ref=:ref
                WHERE org_id=:org AND id=:refund
                """),
                dict(org=e.org_id, refund=e.refund_id, ref=e.refund_ref),
            )
            resolution = {"kind": "FULL_UNFUNDED_REFUND", "refund_id": str(e.refund_id)}
            _resolve(conn, e.org_id, row, resolution)
            _audit(
                conn,
                e.org_id,
                None,
                case,
                "CAPTURE_REFUND_VERIFIED",
                "Verified full unfulfilled capture refund",
                resolution,
            )
        if event["processed_at"] is None:
            conn.execute(
                text("""
                UPDATE commerce.payment_events SET processed_at=clock_timestamp()
                WHERE provider_id=:provider AND provider_event_id=:event
                """),
                event_params,
            )
        return e.refund_id
