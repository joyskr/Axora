"""Internal capture-exception reconciliation and full unfulfilled-payment refund.

No HTTP routes, provider submission, real monetary refund or production write grants.
Full unused purchased-credit refunds supported; other funded and partial reversals stay gated.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from ..identity.access_tokens import AccessClaims
from ..identity.rbac import require_permission
from .ledger import LedgerConflict, _lots, _move, _now, _revision, _wallet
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
    outcome: str = "COMPLETED"


class RefundVerifier(Protocol):
    """Trusted adapter verifies terminal success or definitive no-settlement failure."""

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
            WHERE r.org_id=:org AND r.id=:case
              AND r.details->>'operation' IN ('CAPTURE','FUNDED_REFUND')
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
        if row["details"].get("operation") != "CAPTURE":
            raise LedgerConflict("Capture reconciliation required")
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
        if row["details"].get("operation") != "CAPTURE":
            raise LedgerConflict("Capture reconciliation required")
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
    bound = next((candidate for candidate in refunds if candidate["id"] == refund), None)
    if (
        bound is None
        or row["details"].get("refund_id") != str(refund)
        or bound["amount_minor"] != row["amount_minor"]
        or bound["currency"] != row["currency"]
    ):
        raise LedgerConflict("Refund does not match original capture exception")
    if row["details"].get("operation") != "FUNDED_REFUND":
        if len(refunds) != 1:
            raise LedgerConflict("Ambiguous unfulfilled capture refund")
    elif bound["status"] != "FAILED" and any(
        candidate["id"] != refund and candidate["status"] != "FAILED" for candidate in refunds
    ):
        raise LedgerConflict("Conflicting active or settled refund")
    return bound


def _funded_lot(conn: Connection, org: UUID, payment: UUID) -> RowMapping:
    allocation = conn.execute(
        text("""
        SELECT a.id FROM commerce.credit_allocations a
        JOIN commerce.order_fulfillments f ON f.org_id=a.org_id AND f.payment_id=a.payment_id
        JOIN commerce.purchase_orders o ON o.org_id=f.org_id AND o.id=f.order_id
        WHERE a.org_id=:org AND a.payment_id=:payment AND a.kind='PURCHASED'
          AND a.expires_at IS NULL AND o.status='FULFILLED'
          AND o.kind IN ('CREDIT_PACK','CUSTOM_CREDITS')
          AND a.source_key='purchase:'||o.id::text
        """),
        dict(org=org, payment=payment),
    ).scalar_one_or_none()
    if allocation is None:
        raise LedgerConflict("Original purchased payment required")
    lot = next((lot for lot in _lots(conn, org) if lot["id"] == allocation), None)
    blocked = conn.execute(
        text("""
        SELECT EXISTS(
          SELECT 1 FROM commerce.chargebacks WHERE org_id=:org AND payment_id=:payment
          UNION ALL
          SELECT 1 FROM commerce.credit_allocations
          WHERE org_id=:org AND source_allocation_id=:allocation
        )
        """),
        dict(org=org, payment=payment, allocation=allocation),
    ).scalar_one()
    if (
        lot is None
        or blocked
        or any(lot[k] for k in ("reserved_units", "used_units", "expired_units"))
    ):
        raise LedgerConflict("Reserved, consumed or disputed credits require separate review")
    return lot


def _validate_funded_retry(
    conn: Connection,
    org: UUID,
    payment: UUID,
    lot: RowMapping,
    history: list[RowMapping],
    retry_failed: UUID,
) -> None:
    """Require every predecessor to be a proven terminal no-settlement failure."""
    if not history or not any(r["id"] == retry_failed for r in history):
        raise LedgerConflict("Prior failed refund required")
    for refund in history:
        if refund["status"] != "FAILED" or not refund["provider_ref"]:
            raise LedgerConflict("Refund retry requires final no-settlement evidence")
        evidence = conn.execute(
            text("""
                SELECT EXISTS (
                    SELECT 1 FROM commerce.reconciliation_records c
                    JOIN commerce.credit_financial_holds h
                      ON h.org_id=c.org_id AND h.refund_id=:refund
                    WHERE c.org_id=:org AND c.payment_id=:payment AND c.status='RESOLVED'
                      AND c.details->>'operation'='FUNDED_REFUND'
                      AND c.details->>'refund_id'=:ref
                      AND c.details->'resolution'->>'kind'='REFUND_FAILED_NO_SETTLEMENT'
                      AND c.details->'resolution'->>'refund_id'=:ref
                      AND h.allocation_id=:lot AND h.units=:units AND h.status='RELEASED'
                )
            """),
            dict(
                org=org,
                payment=payment,
                refund=refund["id"],
                ref=str(refund["id"]),
                lot=lot["id"],
                units=lot["granted_units"],
            ),
        ).scalar_one()
        if not evidence:
            raise LedgerConflict("Refund retry requires final no-settlement evidence")
    superseded = conn.execute(
        text("""
            SELECT EXISTS(SELECT 1 FROM commerce.reconciliation_records
            WHERE org_id=:org AND payment_id=:payment AND details->>'retry_of'=:ref)
        """),
        dict(org=org, payment=payment, ref=str(retry_failed)),
    ).scalar_one()
    if superseded:
        raise LedgerConflict("Refund retry must target the latest failed predecessor")


def request_funded_refund(
    conn: Connection,
    org: UUID,
    claims: AccessClaims,
    payment: UUID,
    key: str,
    reason_code: str,
    reason: str,
    *,
    retry_failed: UUID | None = None,
) -> tuple[UUID, UUID]:
    """Request a documented full unused-credit exception; explicit failed retries only."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        _finance(conn, claims, "finance.refunds.request", reason)
        if reason_code not in ("PAYMENT_ERROR", "UNAUTHORIZED_PAYMENT", "MANDATORY_EXCEPTION"):
            raise LedgerConflict("Approved exceptional refund reason required")
        request = [str(payment), reason_code, reason]
        if retry_failed is not None:
            request.append(str(retry_failed))
        params, prior = _claim(conn, org, claims.user_id, "requestFundedRefund", key, request)
        if prior is not None:
            refund = conn.execute(
                text("""
                SELECT CAST(details->>'refund_id' AS uuid)
                FROM commerce.reconciliation_records WHERE org_id=:org AND id=:id
                  AND payment_id=:payment AND details->>'operation'='FUNDED_REFUND'
                """),
                dict(org=org, id=prior, payment=payment),
            ).scalar_one()
            return prior, UUID(str(refund))
        lot = _funded_lot(conn, org, payment)
        history = _refunds(conn, org, payment)
        if lot["available_units"] != lot["granted_units"]:
            raise LedgerConflict("Existing refund or unavailable purchased units")
        if retry_failed is None:
            if history:
                raise LedgerConflict("Existing refund or unavailable purchased units")
        else:
            _validate_funded_retry(conn, org, payment, lot, history, retry_failed)
        evidence = (
            conn.execute(
                text("""
                SELECT amount_minor,currency FROM commerce.payment_transactions
                WHERE org_id=:org AND id=:payment AND amount_minor>0
                """),
                dict(org=org, payment=payment),
            )
            .mappings()
            .one()
        )
        case, refund = uuid7(), uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.refunds
            (id,org_id,payment_id,amount_minor,currency,reason_code,reason_detail,status)
            VALUES (:id,:org,:payment,:amount,:currency,:code,:reason,'REQUESTED')
            """),
            dict(
                id=refund,
                org=org,
                payment=payment,
                amount=evidence["amount_minor"],
                currency=evidence["currency"],
                code=reason_code,
                reason=reason,
            ),
        )
        conn.execute(
            text("""
            INSERT INTO commerce.reconciliation_records
            (id,org_id,payment_id,status,reason,details)
            VALUES (:id,:org,:payment,'UNDER_REVIEW',:reason,CAST(:details AS jsonb))
            """),
            dict(
                id=case,
                org=org,
                payment=payment,
                reason=reason_code,
                details=json.dumps(
                    {
                        "operation": "FUNDED_REFUND",
                        "refund_id": str(refund),
                        **({"retry_of": str(retry_failed)} if retry_failed is not None else {}),
                    }
                ),
            ),
        )
        _move(
            conn,
            org,
            lot["id"],
            uuid7(),
            0,
            "FREEZE",
            "AVAILABLE",
            "FROZEN",
            lot["granted_units"],
            _now(conn),
            "FUNDED_REFUND_REQUEST",
            None,
        )
        conn.execute(
            text("""
            INSERT INTO commerce.credit_financial_holds
            (id,org_id,allocation_id,refund_id,units,status)
            VALUES (:id,:org,:allocation,:refund,:units,'FROZEN')
            """),
            dict(
                id=uuid7(),
                org=org,
                allocation=lot["id"],
                refund=refund,
                units=lot["granted_units"],
            ),
        )
        _revision(conn, org)
        _audit(
            conn,
            org,
            claims.user_id,
            case,
            "FUNDED_REFUND_REQUESTED",
            reason,
            {"refund_id": str(refund), "reason_code": reason_code},
        )
        _complete(conn, params, case)
        return case, refund


def _funded_hold(
    conn: Connection, org: UUID, row: RowMapping, refund: UUID, status: str
) -> tuple[RowMapping, RowMapping]:
    lot = _funded_lot(conn, org, row["payment_id"])
    hold = (
        conn.execute(
            text("""
            SELECT id,units,status FROM commerce.credit_financial_holds
            WHERE org_id=:org AND allocation_id=:lot AND refund_id=:refund FOR UPDATE
            """),
            dict(org=org, lot=lot["id"], refund=refund),
        )
        .mappings()
        .one_or_none()
    )
    bucket, expected = {
        "COMPLETED": ("revoked_units", "REVOKED"),
        "REJECTED": ("available_units", "RELEASED"),
        "FAILED": ("available_units", "RELEASED"),
    }.get(status, ("frozen_units", "FROZEN"))
    if (
        hold is None
        or hold["status"] != expected
        or hold["units"] != lot["granted_units"]
        or lot[bucket] != hold["units"]
    ):
        raise LedgerConflict("Funded refund hold inconsistent")
    return lot, hold


def _eligible(conn: Connection, org: UUID, row: RowMapping, refund: UUID, status: str) -> None:
    if row["details"].get("operation") == "FUNDED_REFUND":
        _funded_hold(conn, org, row, refund, status)
    else:
        _unfunded(conn, org, row["payment_id"])


def _release_funded_hold(
    conn: Connection, org: UUID, row: RowMapping, refund: UUID, *, revoke: bool
) -> None:
    lot, hold = _funded_hold(conn, org, row, refund, "PROCESSING")
    _move(
        conn,
        org,
        lot["id"],
        uuid7(),
        0,
        "REVOKE" if revoke else "UNFREEZE",
        "FROZEN",
        "REVOKED" if revoke else "AVAILABLE",
        hold["units"],
        _now(conn),
        "FUNDED_REFUND_VERIFIED" if revoke else "FUNDED_REFUND_RELEASE",
        None,
    )
    conn.execute(
        text("UPDATE commerce.credit_financial_holds SET status=:status WHERE id=:id"),
        dict(status="REVOKED" if revoke else "RELEASED", id=hold["id"]),
    )
    _revision(conn, org)


def reject_exception_refund(
    conn: Connection,
    org: UUID,
    claims: AccessClaims,
    case: UUID,
    refund: UUID,
    key: str,
    reason: str,
) -> UUID:
    """Reject before submission; never release credits from an ambiguous remote refund."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        _finance(conn, claims, "finance.refunds.approve", reason)
        row = _case(conn, org, case)
        params, prior = _claim(
            conn, org, claims.user_id, "rejectCaptureRefund", key, [str(case), str(refund), reason]
        )
        if prior is not None:
            return prior
        bound = _bound_refund(conn, org, row, refund)
        if (
            row["status"] != "UNDER_REVIEW"
            or bound["status"] not in ("REQUESTED", "APPROVED")
            or bound["provider_ref"] is not None
        ):
            raise LedgerConflict("Refund cannot be rejected after submission")
        _eligible(conn, org, row, refund, bound["status"])
        if row["details"].get("operation") == "FUNDED_REFUND":
            _release_funded_hold(conn, org, row, refund, revoke=False)
        conn.execute(
            text("UPDATE commerce.refunds SET status='REJECTED' WHERE org_id=:org AND id=:id"),
            dict(org=org, id=refund),
        )
        resolution = {"kind": "REFUND_REJECTED", "refund_id": str(refund)}
        # An unfunded capture still requires financial resolution; never close it on rejection.
        if row["details"].get("operation") == "FUNDED_REFUND":
            _resolve(conn, org, row, resolution)
        _audit(conn, org, claims.user_id, case, "REFUND_REJECTED", reason, resolution)
        _complete(conn, params, refund)
        return refund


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
        bound = _bound_refund(conn, org, row, refund)
        _eligible(conn, org, row, refund, bound["status"])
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
        bound = _bound_refund(conn, org, row, refund)
        _eligible(conn, org, row, refund, bound["status"])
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
    """Record trusted terminal full-refund evidence; ambiguous outcomes cannot release holds."""
    e = verifier.verify(payload, signature)
    if (
        e.outcome not in ("COMPLETED", "FAILED_NO_SETTLEMENT")
        or type(e.amount_minor) is not int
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
            WHERE org_id=:org AND payment_id=:payment
              AND details->>'operation' IN ('CAPTURE','FUNDED_REFUND')
              AND details->>'refund_id'=:refund
            """),
            dict(org=e.org_id, payment=e.payment_id, refund=str(e.refund_id)),
        ).scalar_one_or_none()
        if case is None:
            raise LedgerConflict("Verified refund correlation required")
        row = _case(conn, e.org_id, case)
        bound = _bound_refund(conn, e.org_id, row, e.refund_id)
        if bound["status"] != "FAILED":
            _eligible(conn, e.org_id, row, e.refund_id, bound["status"])
        funded = row["details"].get("operation") == "FUNDED_REFUND"
        failed = e.outcome == "FAILED_NO_SETTLEMENT"
        terminal = "FAILED" if failed else "COMPLETED"
        event_type = "REFUND_FAILED_NO_SETTLEMENT" if failed else "REFUND_VERIFIED"
        kind = (
            "REFUND_FAILED_NO_SETTLEMENT"
            if failed
            else ("FULL_FUNDED_REFUND" if funded else "FULL_UNFUNDED_REFUND")
        )
        resolution = {
            "kind": kind,
            "refund_id": str(e.refund_id),
        }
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
            provider=e.provider_id,
            event=e.event_id,
            digest=hashlib.sha256(payload).hexdigest(),
            event_type=event_type,
        )
        conn.execute(
            text("""
            INSERT INTO commerce.payment_events
            (provider_id,provider_event_id,verified_at,event_type,payload_hash)
            VALUES (:provider,:event,clock_timestamp(),:event_type,:digest)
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
        if event["payload_hash"] != event_params["digest"] or event["event_type"] != event_type:
            raise LedgerConflict("Conflicting verified refund event")
        if bound["status"] in ("COMPLETED", "FAILED"):
            stored = row["details"].get("resolution" if funded or not failed else "last_failure")
            expected_case = "UNDER_REVIEW" if failed and not funded else "RESOLVED"
            if (
                bound["status"] != terminal
                or bound["provider_ref"] != e.refund_ref
                or row["status"] != expected_case
                or stored != resolution
            ):
                raise LedgerConflict("Conflicting completed refund or terminal failure")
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
                UPDATE commerce.refunds SET status=:status,provider_ref=:ref
                WHERE org_id=:org AND id=:refund
                """),
                dict(org=e.org_id, refund=e.refund_id, ref=e.refund_ref, status=terminal),
            )
            if funded:
                _release_funded_hold(conn, e.org_id, row, e.refund_id, revoke=not failed)
            if failed and not funded:
                # A failed return of an unfunded capture is not financial resolution.
                conn.execute(
                    text("""
                        UPDATE commerce.reconciliation_records
                        SET details=details||CAST(:details AS jsonb)
                        WHERE org_id=:org AND id=:case
                    """),
                    dict(org=e.org_id, case=case, details=json.dumps({"last_failure": resolution})),
                )
            else:
                _resolve(conn, e.org_id, row, resolution)
            _audit(
                conn,
                e.org_id,
                None,
                case,
                event_type if failed else "CAPTURE_REFUND_VERIFIED",
                "Verified final no-settlement failure" if failed else "Verified full refund",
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
