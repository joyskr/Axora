"""Internal verified full purchased-credit disputes, no gateway or public routes."""

import hashlib
import json
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .ledger import LedgerConflict, _lots, _move, _now, _revision, _wallet


@dataclass(frozen=True)
class VerifiedDispute:
    provider_id: UUID
    event_id: str
    org_id: UUID
    payment_id: UUID
    transaction_ref: str
    dispute_ref: str
    amount_minor: int
    currency: str
    status: Literal["OPEN", "WON", "LOST"]


class DisputeVerifier(Protocol):
    """Trusted adapter verifies provider dispute evidence and terminal outcomes."""

    def verify(self, payload: bytes, signature: str) -> VerifiedDispute: ...


def _purchase(conn: Connection, e: VerifiedDispute) -> RowMapping:
    row = (
        conn.execute(
            text("""
            SELECT o.id,o.snapshot,p.amount_minor,p.currency,p.provider_transaction_ref
            FROM commerce.payment_transactions p JOIN commerce.order_fulfillments f
              ON f.org_id=p.org_id AND f.payment_id=p.id AND f.order_id=p.order_id
            JOIN commerce.purchase_orders o ON o.org_id=f.org_id AND o.id=f.order_id
            WHERE p.org_id=:org AND p.id=:payment AND p.provider_id=:provider
              AND o.status='FULFILLED' AND o.kind IN ('CREDIT_PACK','CUSTOM_CREDITS')
            """),
            dict(org=e.org_id, payment=e.payment_id, provider=e.provider_id),
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or row["provider_transaction_ref"] != e.transaction_ref
        or row["amount_minor"] != e.amount_minor
        or row["currency"] != e.currency
    ):
        raise LedgerConflict("Full verified purchased-credit payment required")
    allocations = (
        conn.execute(
            text("""
            SELECT id FROM commerce.credit_allocations
            WHERE org_id=:org AND payment_id=:payment AND kind='PURCHASED'
              AND source_key=:key AND expires_at IS NULL
            """),
            dict(org=e.org_id, payment=e.payment_id, key=f"purchase:{row['id']}"),
        )
        .scalars()
        .all()
    )
    if len(allocations) != 1:
        raise LedgerConflict("Single original purchased allocation required")
    lot = next((v for v in _lots(conn, e.org_id) if v["id"] == allocations[0]), None)
    if lot is None or lot["granted_units"] != row["snapshot"].get("credit_units"):
        raise LedgerConflict("Purchased allocation evidence mismatch")
    blocked = conn.execute(
        text("""
        SELECT EXISTS(
          SELECT 1 FROM commerce.refunds r
          WHERE r.org_id=:org AND r.payment_id=:payment
            AND NOT (
              (
                (r.status='FAILED' AND r.provider_ref IS NOT NULL)
                OR (r.status='REJECTED' AND r.provider_ref IS NULL)
              ) AND EXISTS (
                SELECT 1 FROM commerce.credit_financial_holds h
                JOIN commerce.reconciliation_records c
                  ON c.org_id=r.org_id AND c.payment_id=r.payment_id
                  AND c.details->>'refund_id'=r.id::text
                WHERE h.org_id=r.org_id AND h.allocation_id=:lot
                  AND h.refund_id=r.id AND h.status='RELEASED'
                  AND h.units=:granted AND c.status='RESOLVED'
                  AND c.details->>'operation'='FUNDED_REFUND'
                  AND c.details->'resolution'->>'refund_id'=r.id::text
                  AND c.details->'resolution'->>'kind'=CASE
                    WHEN r.status='FAILED' THEN 'REFUND_FAILED_NO_SETTLEMENT'
                    ELSE 'REFUND_REJECTED'
                  END
              )
            )
          UNION ALL
          SELECT 1 FROM commerce.credit_allocations
          WHERE org_id=:org AND source_allocation_id=:lot
        )
        """),
        dict(org=e.org_id, payment=e.payment_id, lot=lot["id"], granted=lot["granted_units"]),
    ).scalar_one()
    if blocked:
        raise LedgerConflict("Refund or derived allocation requires separate reconciliation")
    return lot


def _audit(conn: Connection, e: VerifiedDispute, dispute: UUID) -> None:
    conn.execute(
        text("""
        INSERT INTO ops.audit_logs
        (id,org_id,actor_service,action,target_type,target_id,reason,request_id,metadata)
        VALUES (:id,:org,'commerce_chargebacks',:action,'CHARGEBACK',:target,
                'Verified provider dispute event',:request,CAST(:metadata AS jsonb))
        """),
        dict(
            id=uuid7(),
            org=e.org_id,
            target=dispute,
            action=f"CHARGEBACK_{e.status}",
            request=uuid7(),
            metadata=json.dumps({"payment_id": str(e.payment_id)}),
        ),
    )


def _event(conn: Connection, e: VerifiedDispute, payload: bytes) -> bool:
    params = dict(
        provider=e.provider_id,
        event=e.event_id,
        digest=hashlib.sha256(payload).hexdigest(),
    )
    conn.execute(
        text("""
        INSERT INTO commerce.payment_events
        (provider_id,provider_event_id,verified_at,event_type,payload_hash)
        VALUES (:provider,:event,clock_timestamp(),'DISPUTE_VERIFIED',:digest)
        ON CONFLICT (provider_id,provider_event_id) DO NOTHING
        """),
        params,
    )
    row = (
        conn.execute(
            text("""
            SELECT event_type,payload_hash,processed_at FROM commerce.payment_events
            WHERE provider_id=:provider AND provider_event_id=:event FOR UPDATE
            """),
            params,
        )
        .mappings()
        .one()
    )
    if row["event_type"] != "DISPUTE_VERIFIED" or row["payload_hash"] != params["digest"]:
        raise LedgerConflict("Conflicting provider dispute event")
    return row["processed_at"] is not None


def _open(conn: Connection, e: VerifiedDispute, lot: RowMapping) -> UUID:
    previous = conn.execute(
        text("""
        SELECT id FROM commerce.chargebacks
        WHERE org_id=:org AND payment_id=:payment LIMIT 1
        """),
        dict(org=e.org_id, payment=e.payment_id),
    ).scalar_one_or_none()
    if previous is not None or any(
        lot[k] for k in ("frozen_units", "expired_units", "revoked_units")
    ):
        raise LedgerConflict("Existing dispute or financial movement")
    other_hold = conn.execute(
        text("""
            SELECT id FROM commerce.credit_financial_holds WHERE allocation_id=:id
              AND (status<>'RELEASED' OR refund_id IS NULL) LIMIT 1
        """),
        dict(id=lot["id"]),
    ).scalar_one_or_none()
    if other_hold is not None:
        raise LedgerConflict("Existing allocation financial hold")
    dispute = uuid7()
    conn.execute(
        text("""
        INSERT INTO commerce.chargebacks
        (id,org_id,payment_id,provider_dispute_ref,status,amount_minor)
        VALUES (:id,:org,:payment,:ref,'OPEN',:amount)
        """),
        dict(
            id=dispute,
            org=e.org_id,
            payment=e.payment_id,
            ref=e.dispute_ref,
            amount=e.amount_minor,
        ),
    )
    units = int(lot["available_units"])
    if units:
        _move(
            conn,
            e.org_id,
            lot["id"],
            uuid7(),
            0,
            "FREEZE",
            "AVAILABLE",
            "FROZEN",
            units,
            _now(conn),
            "CHARGEBACK_OPEN",
            None,
        )
        conn.execute(
            text("""
            INSERT INTO commerce.credit_financial_holds
            (id,org_id,allocation_id,chargeback_id,units,status)
            VALUES (:id,:org,:lot,:dispute,:units,'FROZEN')
            """),
            dict(id=uuid7(), org=e.org_id, lot=lot["id"], dispute=dispute, units=units),
        )
        _revision(conn, e.org_id)
    _audit(conn, e, dispute)
    return dispute


def _finish(conn: Connection, e: VerifiedDispute, dispute: UUID, lot: RowMapping) -> None:
    if lot["reserved_units"]:
        raise LedgerConflict("Active reservations require settlement before dispute resolution")
    if lot["available_units"] or lot["expired_units"] or lot["revoked_units"]:
        raise LedgerConflict("Dispute allocation projection inconsistent")
    hold = (
        conn.execute(
            text("""
            SELECT id,units,status FROM commerce.credit_financial_holds
            WHERE org_id=:org AND allocation_id=:lot AND chargeback_id=:dispute FOR UPDATE
            """),
            dict(org=e.org_id, lot=lot["id"], dispute=dispute),
        )
        .mappings()
        .one_or_none()
    )
    units = int(lot["frozen_units"])
    if (hold is None and units) or (
        hold is not None and (hold["units"] != units or hold["status"] != "FROZEN")
    ):
        raise LedgerConflict("Dispute hold projection inconsistent")
    lost = e.status == "LOST"
    if units:
        _move(
            conn,
            e.org_id,
            lot["id"],
            uuid7(),
            0,
            "REVOKE" if lost else "UNFREEZE",
            "FROZEN",
            "REVOKED" if lost else "AVAILABLE",
            units,
            _now(conn),
            f"CHARGEBACK_{e.status}",
            None,
        )
        conn.execute(
            text("UPDATE commerce.credit_financial_holds SET status=:status WHERE id=:id"),
            dict(status="REVOKED" if lost else "RELEASED", id=hold["id"] if hold else None),
        )
        _revision(conn, e.org_id)
    conn.execute(
        text("""
        UPDATE commerce.chargebacks SET status=:status,deficit_units=:deficit
        WHERE org_id=:org AND id=:id
        """),
        dict(
            status=e.status,
            deficit=lot["used_units"] if lost else 0,
            org=e.org_id,
            id=dispute,
        ),
    )
    _audit(conn, e, dispute)


def process_dispute_webhook(
    conn: Connection, verifier: DisputeVerifier, payload: bytes, signature: str
) -> UUID:
    """Freeze, release or revoke only original paid units; caller commits before ACK.

    Partial, subscription, overlapping refund and out-of-order terminal evidence
    require separate reconciliation. Active reservations settle before terminal reversal.
    """
    e = verifier.verify(payload, signature)
    if (
        e.status not in ("OPEN", "WON", "LOST")
        or type(e.amount_minor) is not int
        or not 0 < e.amount_minor <= 2**63 - 1
        or any(
            not isinstance(ref, str) or not 0 < len(ref) <= 512
            for ref in (e.event_id, e.transaction_ref, e.dispute_ref)
        )
    ):
        raise LedgerConflict("Invalid verified dispute evidence")
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, e.org_id)
        lot = _purchase(conn, e)
        # Provider dispute reference is globally unique in the frozen schema.
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:identity,0))"),
            dict(identity=f"chargeback:{e.dispute_ref}"),
        )
        prior = (
            conn.execute(
                text("""
                SELECT id,org_id,payment_id,status,amount_minor FROM commerce.chargebacks
                WHERE provider_dispute_ref=:ref FOR UPDATE
                """),
                dict(ref=e.dispute_ref),
            )
            .mappings()
            .one_or_none()
        )
        processed = _event(conn, e, payload)
        if prior is None:
            if processed or e.status != "OPEN":
                raise LedgerConflict("Dispute opening evidence required")
            dispute = _open(conn, e, lot)
        else:
            if (
                prior["org_id"] != e.org_id
                or prior["payment_id"] != e.payment_id
                or prior["amount_minor"] != e.amount_minor
            ):
                raise LedgerConflict("Conflicting dispute reference")
            dispute = UUID(str(prior["id"]))
            if e.status != "OPEN" and prior["status"] != e.status:
                if processed or prior["status"] not in ("OPEN", "UNDER_REVIEW"):
                    raise LedgerConflict("Conflicting dispute outcome")
                _finish(conn, e, dispute, lot)
        if not processed:
            conn.execute(
                text("""
                UPDATE commerce.payment_events SET processed_at=clock_timestamp()
                WHERE provider_id=:provider AND provider_event_id=:event
                """),
                dict(provider=e.provider_id, event=e.event_id),
            )
        return dispute
