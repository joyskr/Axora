"""Internal scheduled maintenance unit, not a running scheduler or mandate executor."""

import json
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid7

from sqlalchemy import Connection, text

from .ledger import LedgerConflict, _now, _wallet, expire_available
from .subscription_lifecycle import _latest, _storage, expire_paid_subscription
from .subscription_service import issue_current_subscription_cycle


@dataclass(frozen=True)
class MaintenanceResult:
    expired_units: int
    subscription_action: str
    grace_transition: UUID | None


def maintain_billing(
    conn: Connection, org: UUID, *, grace_duration: timedelta
) -> MaintenanceResult:
    """Issue only current funded cycles and preserve pending renewal payment evidence.

    Grace duration is trusted reviewed configuration, not a client input. No deletion,
    automatic money movement or mandate creation occurs. Overquota media stays intact.
    """
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    if not timedelta(0) < grace_duration <= timedelta(days=365):
        raise LedgerConflict("Reviewed positive storage grace duration required")
    with conn.begin_nested():
        _wallet(conn, org)
        now = _now(conn)
        expired = expire_available(conn, org)
        subscription = conn.execute(
            text("""
            SELECT id FROM commerce.subscriptions WHERE org_id=:org
            AND status IN ('ACTIVE','PAST_DUE') FOR UPDATE
            """),
            dict(org=org),
        ).scalar_one_or_none()
        action = "NONE"
        if subscription is not None:
            current = _latest(conn, org)
            if current["starts_at"] <= now < current["ends_at"]:
                if current["status"] == "ACTIVE":
                    issue_current_subscription_cycle(conn, org, current["period_id"])
                    action = "FUNDED_CYCLE"
            elif current["ends_at"] <= now:
                # A manual renewal capture/payment attempt may be in flight. Do not
                # expire the subscription underneath its exact locked renewal order.
                pending = conn.execute(
                    text("""
                    SELECT o.id FROM commerce.purchase_orders o
                    WHERE o.org_id=:org AND o.kind='RENEWAL' AND o.status='PENDING'
                      AND o.snapshot->>'prior_period_id'=:period AND (
                        o.expires_at>:now OR EXISTS (
                          SELECT 1 FROM commerce.payment_attempts a
                          WHERE a.org_id=o.org_id AND a.order_id=o.id
                            AND a.status IN ('CREATED','PENDING','SUCCEEDED')
                        ) OR EXISTS (
                          SELECT 1 FROM commerce.payment_transactions p
                          WHERE p.org_id=o.org_id AND p.order_id=o.id
                        )
                      ) LIMIT 1
                    """),
                    dict(org=org, period=str(current["period_id"]), now=now),
                ).scalar_one_or_none()
                if pending is not None:
                    action = "RENEWAL_RECONCILIATION"
                elif current["auto_renew"]:
                    # There is no approved durable mandate or automatic submission
                    # contract yet. Never fabricate an authorized renewal.
                    action = "MANDATE_REQUIRED"
                elif expire_paid_subscription(conn, org):
                    action = "EXPIRED"
        storage = _storage(conn, org)
        transitions = (
            conn.execute(
                text("""
                SELECT id,quota_bytes,grace_deadline,status FROM assets.storage_transitions
                WHERE org_id=:org AND status IN ('GRACE','CLEANUP')
                ORDER BY effective_at DESC FOR UPDATE
                """),
                dict(org=org),
            )
            .mappings()
            .all()
        )
        if len(transitions) > 1:
            raise LedgerConflict("Ambiguous current storage grace")
        within = (
            storage["used_bytes"] + storage["reserved_bytes"]
            <= conn.execute(
                text("SELECT quota_bytes FROM assets.storage_usage WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
        )
        transition = transitions[0] if transitions else None
        if within and transition is not None:
            conn.execute(
                text("UPDATE assets.storage_transitions SET status='RESOLVED' WHERE id=:id"),
                dict(id=transition["id"]),
            )
            return MaintenanceResult(expired, action, None)
        if within:
            return MaintenanceResult(expired, action, None)
        if transition is not None:
            # Deadline is immutable across repeated passes. Cleanup is a handoff,
            # not permission to delete assets or violate retained media deadlines.
            if (
                transition["status"] == "GRACE"
                and transition["grace_deadline"] is not None
                and transition["grace_deadline"] <= now
            ):
                conn.execute(
                    text("UPDATE assets.storage_transitions SET status='CLEANUP' WHERE id=:id"),
                    dict(id=transition["id"]),
                )
            return MaintenanceResult(expired, action, transition["id"])
        if action != "EXPIRED":
            return MaintenanceResult(expired, action, None)
        quota = conn.execute(
            text("SELECT quota_bytes FROM assets.storage_usage WHERE org_id=:org"),
            dict(org=org),
        ).scalar_one()
        new_id = uuid7()
        conn.execute(
            text("""
            INSERT INTO assets.storage_transitions
            (id,org_id,status,effective_at,grace_deadline,quota_bytes,policy_snapshot)
            VALUES (:id,:org,'GRACE',:now,:deadline,:quota,CAST(:policy AS jsonb))
            """),
            dict(
                id=new_id,
                org=org,
                now=now,
                deadline=now + grace_duration,
                quota=quota,
                policy=json.dumps({"reason": "PAID_PERIOD_EXPIRY", "deletion_enabled": False}),
            ),
        )
        return MaintenanceResult(expired, action, new_id)
