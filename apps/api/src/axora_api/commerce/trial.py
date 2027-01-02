"""Internal D-105 admission and cost accounting. No provider dispatch or public route."""

from datetime import UTC, timedelta
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .incentives import evaluate_trial
from .ledger import LedgerConflict, _now, _wallet


def _activation(conn: Connection, org: UUID, user: UUID) -> RowMapping:
    row = (
        conn.execute(
            text("""
                SELECT a.* FROM commerce.trial_activations a
                JOIN iam.users u ON u.id=a.user_id
                JOIN iam.organizations o ON o.id=a.org_id AND o.owner_user_id=a.user_id
                JOIN iam.organization_members m ON m.org_id=a.org_id AND m.user_id=a.user_id
                WHERE a.user_id=:user AND a.org_id=:org AND u.status='ACTIVE'
                  AND u.email_verified_at IS NOT NULL AND o.status='ACTIVE'
                  AND o.kind='PERSONAL' AND m.active
                FOR UPDATE OF a
            """),
            dict(org=org, user=user),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Verified personal trial activation required")
    return row


def activate_trial(conn: Connection, org: UUID, user: UUID) -> UUID:
    """Activate once, using database time and a verified personal account."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        eligible = conn.execute(
            text("""
                SELECT u.id FROM iam.users u
                JOIN iam.organizations o ON o.owner_user_id=u.id
                JOIN iam.organization_members m ON m.org_id=o.id AND m.user_id=u.id
                WHERE u.id=:user AND o.id=:org AND u.status='ACTIVE'
                  AND u.email_verified_at IS NOT NULL AND o.status='ACTIVE'
                  AND o.kind='PERSONAL' AND m.active
                FOR UPDATE OF u
            """),
            dict(org=org, user=user),
        ).scalar_one_or_none()
        if eligible is None:
            raise LedgerConflict("Verified personal trial activation required")
        existing = conn.execute(
            text("SELECT user_id FROM commerce.trial_activations WHERE user_id=:user"),
            dict(user=user),
        ).scalar_one_or_none()
        if existing is not None:
            _activation(conn, org, user)
            return user
        now = _now(conn)
        month = now.astimezone(UTC).date().replace(day=1)
        available = conn.execute(
            text("""
                SELECT EXISTS(SELECT 1 FROM commerce.trial_months
                WHERE month_start=:month AND enabled AND limit_minor>=cost_minor)
                AND NOT EXISTS (
                    SELECT 1 FROM commerce.order_fulfillments WHERE org_id=:org
                )
            """),
            dict(month=month, org=org),
        ).scalar_one()
        if not available:
            raise LedgerConflict("New-user trial unavailable")
        conn.execute(
            text("""
                INSERT INTO commerce.trial_activations(user_id,org_id,activated_at,expires_at)
                VALUES (:user,:org,:now,:expires) ON CONFLICT (user_id) DO NOTHING
            """),
            dict(user=user, org=org, now=now, expires=now + timedelta(hours=24)),
        )
        _activation(conn, org, user)
        return user


def reserve_trial(
    conn: Connection,
    org: UUID,
    user: UUID,
    key: str,
    model: UUID,
    generation_type: str,
    output_count: int,
) -> UUID:
    """Reserve the configured monthly cost atomically; replay cannot reserve twice."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    if not 8 <= len(key) <= 128 or generation_type != "TEXT_TO_IMAGE":
        raise LedgerConflict("Single text-to-image trial required")
    with conn.begin_nested():
        _wallet(conn, org)
        activation = _activation(conn, org, user)
        prior = (
            conn.execute(
                text("""
                    SELECT id,model_version_id FROM commerce.trial_reservations
                    WHERE user_id=:user AND request_key=:key
                """),
                dict(user=user, key=key),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if prior["model_version_id"] != model or output_count != 1:
                raise LedgerConflict("Conflicting trial replay")
            return UUID(str(prior["id"]))
        now = _now(conn)
        month = now.astimezone(UTC).date().replace(day=1)
        budget = (
            conn.execute(
                text("""
                    SELECT b.* FROM commerce.trial_months b
                    JOIN catalog.model_versions v ON v.id=b.model_version_id
                    JOIN catalog.ai_models m ON m.id=v.model_id
                    WHERE month_start=:month AND b.enabled AND v.enabled AND m.enabled
                      AND v.status='PUBLISHED' AND v.effective_at<=:now
                    FOR UPDATE OF b
                """),
                dict(month=month, now=now),
            )
            .mappings()
            .one_or_none()
        )
        if budget is None:
            raise LedgerConflict("Trial monthly budget or model unavailable")
        active = conn.execute(
            text("""
                SELECT EXISTS(SELECT 1 FROM commerce.trial_reservations
                WHERE user_id=:user AND status IN ('RESERVED','SUBMITTED'))
            """),
            dict(user=user),
        ).scalar_one()
        evidence = evaluate_trial(
            activated_at=activation["activated_at"],
            now=now,
            verified_new_user=True,
            already_reserved_or_used=activation["consumed"] or active,
            model_eligible=model == budget["model_version_id"],
            output_count=output_count,
            budget_minor=budget["limit_minor"],
            committed_minor=budget["committed_minor"] + budget["spent_minor"],
            cost_minor=budget["cost_minor"],
        )
        reservation = uuid7()
        conn.execute(
            text("""
                INSERT INTO commerce.trial_reservations
                    (id,user_id,org_id,request_key,month_start,model_version_id,
                     reserved_minor,status,created_at)
                VALUES (:id,:user,:org,:key,:month,:model,:cost,'RESERVED',:now)
            """),
            dict(
                id=reservation,
                user=user,
                org=org,
                key=key,
                month=month,
                model=model,
                cost=evidence.reserved_cost_minor,
                now=now,
            ),
        )
        conn.execute(
            text("""
                UPDATE commerce.trial_months SET committed_minor=committed_minor+:cost
                WHERE month_start=:month
            """),
            dict(month=month, cost=evidence.reserved_cost_minor),
        )
        return reservation


def advance_trial(
    conn: Connection,
    org: UUID,
    user: UUID,
    reservation: UUID,
    action: str,
    *,
    actual_minor: int | None = None,
    evidence_ref: str | None = None,
) -> str:
    """Internal transition. SETTLE requires verified provider cost evidence from a trusted caller.

    Unknown submissions retain commitments; only never-submitted reservations can release.
    A submission consumes the one-time entitlement, even if generation later fails.
    """
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    if action not in ("SUBMIT", "RELEASE", "SETTLE"):
        raise LedgerConflict("Unknown trial action")
    if action == "SETTLE":
        if (
            type(actual_minor) is not int
            or not 0 <= actual_minor <= 2**63 - 1
            or not evidence_ref
            or len(evidence_ref) > 512
        ):
            raise LedgerConflict("Verified cost evidence required")
    elif actual_minor is not None or evidence_ref is not None:
        raise LedgerConflict("Unexpected trial settlement evidence")
    with conn.begin_nested():
        _wallet(conn, org)
        activation = (
            conn.execute(
                text("""
                    SELECT * FROM commerce.trial_activations
                    WHERE user_id=:user AND org_id=:org FOR UPDATE
                """),
                dict(user=user, org=org),
            )
            .mappings()
            .one_or_none()
        )
        row = (
            conn.execute(
                text("""
                    SELECT * FROM commerce.trial_reservations
                    WHERE id=:id AND user_id=:user AND org_id=:org FOR UPDATE
                """),
                dict(id=reservation, user=user, org=org),
            )
            .mappings()
            .one_or_none()
        )
        if activation is None or row is None:
            raise LedgerConflict("Trial reservation unavailable")
        target = {"SUBMIT": "SUBMITTED", "RELEASE": "RELEASED", "SETTLE": "SETTLED"}[action]
        if row["status"] == target:
            if row["actual_minor"] != actual_minor or row["evidence_ref"] != evidence_ref:
                raise LedgerConflict("Conflicting trial settlement replay")
            return target
        if action == "SUBMIT":
            _activation(conn, org, user)
            now = _now(conn)
            if row["status"] != "RESERVED" or now >= activation["expires_at"]:
                raise LedgerConflict("Trial cannot submit")
            if now.astimezone(UTC).date().replace(day=1) != row["month_start"]:
                raise LedgerConflict("Trial month changed; release and reserve again")
            allowed = conn.execute(
                text("""
                    SELECT b.enabled AND b.spent_minor::numeric+b.committed_minor<=b.limit_minor
                        AND v.enabled AND m.enabled AND v.status='PUBLISHED'
                        AND b.model_version_id=:model
                    FROM commerce.trial_months b
                    JOIN catalog.model_versions v ON v.id=b.model_version_id
                    JOIN catalog.ai_models m ON m.id=v.model_id
                    WHERE b.month_start=:month FOR UPDATE OF b
                """),
                dict(month=row["month_start"], model=row["model_version_id"]),
            ).scalar_one()
            if not allowed:
                raise LedgerConflict("Trial dispatch paused")
            conn.execute(
                text("UPDATE commerce.trial_activations SET consumed=true WHERE user_id=:user"),
                dict(user=user),
            )
        else:
            required = "RESERVED" if action == "RELEASE" else "SUBMITTED"
            if row["status"] != required:
                raise LedgerConflict("Invalid trial transition")
            conn.execute(
                text("""
                    UPDATE commerce.trial_months
                    SET committed_minor=committed_minor-:reserved,spent_minor=spent_minor+:actual
                    WHERE month_start=:month
                """),
                dict(
                    reserved=row["reserved_minor"],
                    actual=actual_minor or 0,
                    month=row["month_start"],
                ),
            )
        conn.execute(
            text("""
                UPDATE commerce.trial_reservations
                SET status=:status,actual_minor=:actual,evidence_ref=:evidence WHERE id=:id
            """),
            dict(status=target, actual=actual_minor, evidence=evidence_ref, id=reservation),
        )
        return target
