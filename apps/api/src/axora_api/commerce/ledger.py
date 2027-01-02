"""Internal journal writer; no HTTP exposure or public runtime write grants.

The owning coordinator must validate eligibility, lock in wallet-first order and
commit the job/outbox or finalization in the SAME transaction. No provider or
client can invoke these primitives directly. Savepoints protect failed operations.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text


class LedgerConflict(Exception):
    """Reject unsafe or inconsistent accounting without a partial movement."""


@dataclass(frozen=True)
class Reservation:
    id: UUID
    units: int
    status: str
    charged: int = 0


Mode = Literal["SUCCESS", "PARTIAL", "FAILED", "CANCELLED"]
Bucket = Literal["AVAILABLE", "RESERVED", "USED", "EXPIRED", "FROZEN", "REVOKED"]


def _wallet(conn: Connection, org: UUID) -> UUID:
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    row = conn.execute(
        text("SELECT id FROM commerce.credit_wallets WHERE org_id=:org FOR UPDATE"), {"org": org}
    ).scalar_one_or_none()
    if row is None:
        raise LedgerConflict("Wallet missing")
    return UUID(str(row))


def _now(conn: Connection) -> datetime:
    value = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    if not isinstance(value, datetime):
        raise LedgerConflict("Database clock unavailable")
    return value


def _revision(conn: Connection, org: UUID) -> None:
    conn.execute(
        text("UPDATE commerce.credit_wallets SET revision=revision+1 WHERE org_id=:org"),
        {"org": org},
    )


def _lots(conn: Connection, org: UUID) -> list[RowMapping]:
    rows = (
        conn.execute(
            text("""
        SELECT a.id,a.kind,a.original_kind,a.funding_class,a.granted_units,a.expires_at,
               a.promo_grant_id,a.issued_at,b.available_units,b.reserved_units,b.used_units,
               b.frozen_units,b.expired_units,b.revoked_units
        FROM commerce.credit_allocations a LEFT JOIN commerce.credit_balances b
          ON a.org_id=b.org_id AND a.id=b.allocation_id
        WHERE a.org_id=:org
        ORDER BY CASE WHEN a.original_kind='SUBSCRIPTION' THEN 0 ELSE 1 END,
                 a.expires_at NULLS LAST,a.issued_at,a.id
        """),
            {"org": org},
        )
        .mappings()
        .all()
    )
    for row in rows:
        buckets = [
            row[f"{name}_units"]
            for name in ("available", "reserved", "used", "frozen", "expired", "revoked")
        ]
        if any(v is None or v < 0 for v in buckets) or sum(buckets) != row["granted_units"]:
            raise LedgerConflict("Allocation projection inconsistent")
    return list(rows)


def _journal(
    conn: Connection,
    org: UUID,
    allocation: UUID,
    op: UUID,
    number: int,
    kind: str,
    source: str,
    target: str,
    units: int,
    now: datetime,
    reason: str,
    job: UUID | None,
) -> None:
    conn.execute(
        text("""
        INSERT INTO commerce.credit_ledger_entries
        (id,org_id,allocation_id,operation_id,movement_no,kind,from_bucket,to_bucket,
         units,job_id,reason,occurred_at)
        VALUES (:id,:org,:allocation,:op,:number,:kind,:source,:target,:units,:job,:reason,:now)
        """),
        dict(
            id=uuid7(),
            org=org,
            allocation=allocation,
            op=op,
            number=number,
            kind=kind,
            source=source,
            target=target,
            units=units,
            job=job,
            reason=reason,
            now=now,
        ),
    )


def _move(
    conn: Connection,
    org: UUID,
    allocation: UUID,
    op: UUID,
    number: int,
    kind: str,
    source: Bucket,
    target: Bucket,
    units: int,
    now: datetime,
    reason: str,
    job: UUID | None,
) -> None:
    if units <= 0 or source == target:
        raise LedgerConflict("Invalid movement")
    # Bucket names are closed internal literals, never user input.
    source_col, target_col = source.lower() + "_units", target.lower() + "_units"
    changed = conn.execute(
        text(f"""
        UPDATE commerce.credit_balances SET {source_col}={source_col}-:units,
            {target_col}={target_col}+:units
        WHERE org_id=:org AND allocation_id=:allocation AND {source_col}>=:units
        """),
        dict(org=org, allocation=allocation, units=units),
    ).rowcount
    if changed != 1:
        raise LedgerConflict("Insufficient bucket balance")
    _journal(conn, org, allocation, op, number, kind, source, target, units, now, reason, job)


def _reservation(conn: Connection, org: UUID, job: UUID) -> RowMapping | None:
    return (
        conn.execute(
            text("""
        SELECT id,status,reserved_units FROM commerce.credit_reservations
        WHERE org_id=:org AND job_id=:job
        """),
            dict(org=org, job=job),
        )
        .mappings()
        .one_or_none()
    )


def reserve_for_job(
    conn: Connection,
    org: UUID,
    job: UUID,
    *,
    compatible_promotional_lots: frozenset[UUID] = frozenset(),
) -> Reservation:
    """Reserve the locked quote maximum. Promo lots must be policy-approved by caller."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        wallet = _wallet(conn, org)
        now = _now(conn)
        existing = _reservation(conn, org, job)
        if existing is not None:
            charged = conn.execute(
                text("""
                SELECT COALESCE(sum(consumed_units),0) FROM commerce.credit_reservation_items
                WHERE org_id=:org AND reservation_id=:rid
                """),
                dict(org=org, rid=existing["id"]),
            ).scalar_one()
            return Reservation(
                existing["id"], existing["reserved_units"], existing["status"], int(charged)
            )
        quote = (
            conn.execute(
                text("""
            SELECT j.status,j.deadline,j.accepted_at,q.max_units,q.funding_class,q.expires_at
            FROM jobs.generation_jobs j JOIN jobs.generation_quotes q
              ON j.org_id=q.org_id AND j.quote_id=q.id AND j.requester_id=q.requester_id
            WHERE j.org_id=:org AND j.id=:job FOR UPDATE OF j
            """),
                dict(org=org, job=job),
            )
            .mappings()
            .one_or_none()
        )
        if (
            quote is None
            or quote["status"] != "QUEUED"
            or quote["deadline"] <= now
            or quote["expires_at"] <= now
            or quote["accepted_at"] > now
        ):
            raise LedgerConflict("Job not eligible for reservation")
        remaining = int(quote["max_units"])
        selected: list[tuple[UUID, int]] = []
        for lot in _lots(conn, org):
            if lot["funding_class"] != quote["funding_class"]:
                continue
            if lot["expires_at"] is not None and lot["expires_at"] <= now:
                continue
            if (
                quote["funding_class"] == "PROMOTIONAL"
                and lot["id"] not in compatible_promotional_lots
            ):
                continue
            units = min(remaining, int(lot["available_units"]))
            if units:
                selected.append((lot["id"], units))
                remaining -= units
            if not remaining:
                break
        if remaining:
            raise LedgerConflict("Insufficient eligible credits")
        reservation, op = uuid7(), uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.credit_reservations
            (id,org_id,job_id,wallet_id,status,reserved_units,created_at,deadline)
            VALUES (:id,:org,:job,:wallet,'ACTIVE',:units,:now,:deadline)
            """),
            dict(
                id=reservation,
                org=org,
                job=job,
                wallet=wallet,
                units=quote["max_units"],
                now=now,
                deadline=quote["deadline"],
            ),
        )
        for priority, (allocation, units) in enumerate(selected):
            conn.execute(
                text("""
                INSERT INTO commerce.credit_reservation_items
                (org_id,reservation_id,allocation_id,priority_no,units)
                VALUES (:org,:reservation,:allocation,:priority,:units)
                """),
                dict(
                    org=org,
                    reservation=reservation,
                    allocation=allocation,
                    priority=priority,
                    units=units,
                ),
            )
            _move(
                conn,
                org,
                allocation,
                op,
                priority,
                "RESERVE",
                "AVAILABLE",
                "RESERVED",
                units,
                now,
                "JOB_RESERVATION",
                job,
            )
        _revision(conn, org)
        return Reservation(reservation, quote["max_units"], "ACTIVE")


def expire_available(conn: Connection, org: UUID) -> int:
    """Expire only unreserved credit; retries have no effect after the first movement."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        now, op = _now(conn), uuid7()
        total = 0
        for number, lot in enumerate(_lots(conn, org)):
            if (
                lot["expires_at"] is not None
                and lot["expires_at"] <= now
                and lot["available_units"]
            ):
                units = int(lot["available_units"])
                _move(
                    conn,
                    org,
                    lot["id"],
                    op,
                    number,
                    "EXPIRE",
                    "AVAILABLE",
                    "EXPIRED",
                    units,
                    now,
                    "ALLOCATION_EXPIRY",
                    None,
                )
                total += units
        if total:
            _revision(conn, org)
        return total


def _compensate(
    conn: Connection,
    org: UUID,
    wallet: UUID,
    job: UUID,
    lot: RowMapping,
    op: UUID,
    number: int,
    units: int,
    now: datetime,
    reason: str,
) -> None:
    allocation = uuid7()
    conn.execute(
        text("""
        INSERT INTO commerce.credit_allocations
        (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,issued_at,
         expires_at,promo_grant_id,source_allocation_id,source_key)
        VALUES (:id,:org,:wallet,'COMPENSATION',:original,:funding,:units,:now,
                :expiry,:promo,:source,:key)
        """),
        dict(
            id=allocation,
            org=org,
            wallet=wallet,
            original=lot["original_kind"],
            funding=lot["funding_class"],
            units=units,
            now=now,
            expiry=now + timedelta(days=7),
            promo=lot["promo_grant_id"],
            source=lot["id"],
            key=f"restore:{job}:{lot['id']}",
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
        conn, org, allocation, op, number, "RESTORE", "SOURCE", "AVAILABLE", units, now, reason, job
    )
    conn.execute(
        text("""
        INSERT INTO commerce.credit_restorations
        (id,org_id,source_allocation_id,new_allocation_id,operation_id,job_id,units,reason)
        VALUES (:id,:org,:source,:new,:op,:job,:units,:reason)
        """),
        dict(
            id=uuid7(),
            org=org,
            source=lot["id"],
            new=allocation,
            op=op,
            job=job,
            units=units,
            reason=reason,
        ),
    )


def _hold_disputed_release(
    conn: Connection,
    org: UUID,
    allocation: UUID,
    op: UUID,
    number: int,
    units: int,
    now: datetime,
    reason: str,
    job: UUID,
) -> bool:
    """Redirect unused reserved purchased credits into their active dispute hold."""
    dispute = conn.execute(
        text("""
        SELECT c.id FROM commerce.chargebacks c JOIN commerce.credit_allocations a
          ON a.org_id=c.org_id AND a.payment_id=c.payment_id
        WHERE a.org_id=:org AND a.id=:lot AND a.kind='PURCHASED'
          AND c.status IN ('OPEN','UNDER_REVIEW')
        """),
        dict(org=org, lot=allocation),
    ).scalar_one_or_none()
    if dispute is None:
        return False
    hold = (
        conn.execute(
            text("""
            SELECT id,units FROM commerce.credit_financial_holds
            WHERE org_id=:org AND allocation_id=:lot AND chargeback_id=:dispute
              AND status='FROZEN' FOR UPDATE
            """),
            dict(org=org, lot=allocation, dispute=dispute),
        )
        .mappings()
        .one_or_none()
    )
    frozen = conn.execute(
        text("""SELECT frozen_units FROM commerce.credit_balances
        WHERE org_id=:org AND allocation_id=:lot"""),
        dict(org=org, lot=allocation),
    ).scalar_one()
    if frozen != (hold["units"] if hold is not None else 0):
        raise LedgerConflict("Dispute hold projection inconsistent")
    _move(
        conn,
        org,
        allocation,
        op,
        number,
        "FREEZE",
        "RESERVED",
        "FROZEN",
        units,
        now,
        reason,
        job,
    )
    if hold is None:
        conn.execute(
            text("""
            INSERT INTO commerce.credit_financial_holds
            (id,org_id,allocation_id,chargeback_id,units,status)
            VALUES (:id,:org,:lot,:dispute,:units,'FROZEN')
            """),
            dict(id=uuid7(), org=org, lot=allocation, dispute=dispute, units=units),
        )
    else:
        conn.execute(
            text("UPDATE commerce.credit_financial_holds SET units=units+:units WHERE id=:id"),
            dict(id=hold["id"], units=units),
        )
    return True


def settle_job(conn: Connection, org: UUID, job: UUID, mode: Mode, charged: int) -> Reservation:
    """Settle only after coordinator validated outputs/metering and won FINALIZING."""
    if (
        not conn.in_transaction()
        or type(charged) is not int
        or charged < 0
        or mode not in ("SUCCESS", "PARTIAL", "FAILED", "CANCELLED")
    ):
        raise LedgerConflict("Invalid settlement")
    with conn.begin_nested():
        wallet = _wallet(conn, org)
        now = _now(conn)
        reservation = _reservation(conn, org, job)
        if reservation is None:
            raise LedgerConflict("Reservation missing")
        maximum = int(reservation["reserved_units"])
        if (
            charged > maximum
            or (mode == "FAILED" and charged != 0)
            or (mode == "SUCCESS" and charged != maximum)
            or (mode == "PARTIAL" and not 0 < charged < maximum)
        ):
            raise LedgerConflict("Charge violates reserved quote")
        rid = reservation["id"]
        reason = f"JOB_SETTLEMENT:{mode}"
        if reservation["status"] != "ACTIVE":
            recorded = (
                conn.execute(
                    text("""
                SELECT COALESCE(sum(units) FILTER (WHERE kind='SETTLE'),0) AS charged,
                       count(*) FILTER (WHERE reason=:reason) AS matching,
                       count(*) AS total FROM commerce.credit_ledger_entries
                WHERE org_id=:org AND job_id=:job AND reason LIKE 'JOB_SETTLEMENT:%'
                """),
                    dict(org=org, job=job, reason=reason),
                )
                .mappings()
                .one()
            )
            if (
                recorded["charged"] != charged
                or not recorded["total"]
                or recorded["matching"] != recorded["total"]
            ):
                raise LedgerConflict("Conflicting settlement replay")
            return Reservation(rid, maximum, reservation["status"], charged)
        jobrow = (
            conn.execute(
                text("""
            SELECT j.status,q.independent_outputs FROM jobs.generation_jobs j
            JOIN jobs.generation_quotes q ON j.org_id=q.org_id AND j.quote_id=q.id
            WHERE j.org_id=:org AND j.id=:job FOR UPDATE OF j
            """),
                dict(org=org, job=job),
            )
            .mappings()
            .one_or_none()
        )
        if (
            jobrow is None
            or jobrow["status"] != "FINALIZING"
            or (mode == "PARTIAL" and not jobrow["independent_outputs"])
        ):
            raise LedgerConflict("Finalization not authorized")
        lots = {lot["id"]: lot for lot in _lots(conn, org)}
        items = (
            conn.execute(
                text("""
            SELECT allocation_id,units,consumed_units FROM commerce.credit_reservation_items
            WHERE org_id=:org AND reservation_id=:rid ORDER BY priority_no
            """),
                dict(org=org, rid=rid),
            )
            .mappings()
            .all()
        )
        if sum(item["units"] for item in items) != maximum or any(
            item["consumed_units"] for item in items
        ):
            raise LedgerConflict("Reservation projection inconsistent")
        remaining, number, op = charged, 0, uuid7()
        for item in items:
            lot = lots.get(item["allocation_id"])
            if lot is None:
                raise LedgerConflict("Reservation allocation missing")
            units = int(item["units"])
            consumed = min(remaining, units)
            unused = units - consumed
            remaining -= consumed
            if consumed:
                _move(
                    conn,
                    org,
                    lot["id"],
                    op,
                    number,
                    "SETTLE",
                    "RESERVED",
                    "USED",
                    consumed,
                    now,
                    reason,
                    job,
                )
                number += 1
                conn.execute(
                    text("""
                    UPDATE commerce.credit_reservation_items SET consumed_units=:units
                    WHERE org_id=:org AND reservation_id=:rid AND allocation_id=:id
                    """),
                    dict(units=consumed, org=org, rid=rid, id=lot["id"]),
                )
            if unused:
                if _hold_disputed_release(
                    conn, org, lot["id"], op, number, unused, now, reason, job
                ):
                    number += 1
                    continue
                expired = lot["expires_at"] is not None and lot["expires_at"] <= now
                if expired:
                    _move(
                        conn,
                        org,
                        lot["id"],
                        op,
                        number,
                        "EXPIRE",
                        "RESERVED",
                        "EXPIRED",
                        unused,
                        now,
                        reason,
                        job,
                    )
                    number += 1
                    if mode in ("FAILED", "PARTIAL"):
                        _compensate(conn, org, wallet, job, lot, op, number, unused, now, reason)
                        number += 1
                else:
                    _move(
                        conn,
                        org,
                        lot["id"],
                        op,
                        number,
                        "RELEASE",
                        "RESERVED",
                        "AVAILABLE",
                        unused,
                        now,
                        reason,
                        job,
                    )
                    number += 1
        status = "RESTORED" if mode == "FAILED" else "SETTLED" if charged else "RELEASED"
        conn.execute(
            text("""
            UPDATE commerce.credit_reservations SET status=:status WHERE org_id=:org AND id=:rid
            """),
            dict(status=status, org=org, rid=rid),
        )
        _revision(conn, org)
        return Reservation(rid, maximum, status, charged)


def issue_purchased_credits(conn: Connection, org: UUID, order: UUID) -> UUID:
    """Issue once from a verified fulfilled credit order, never from client units.

    Internal locked order snapshot must carry credit_units and (for packs)
    pack_version_id. Payment coordinator owns signature/tax validation, capture,
    fulfillment and snapshot construction, atomically with this writer.
    """
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        wallet = _wallet(conn, org)
        row = (
            conn.execute(
                text("""
            SELECT o.kind,o.snapshot,o.amount_minor,f.payment_id
            FROM commerce.purchase_orders o
            JOIN commerce.order_fulfillments f ON f.org_id=o.org_id AND f.order_id=o.id
            JOIN commerce.payment_transactions p
              ON p.org_id=f.org_id AND p.order_id=f.order_id AND p.id=f.payment_id
             AND p.amount_minor=f.amount_minor AND p.currency=f.currency
            JOIN commerce.payment_attempts a
              ON a.org_id=p.org_id AND a.order_id=p.order_id AND a.id=p.attempt_id
             AND a.provider_id=p.provider_id
            WHERE o.org_id=:org AND o.id=:order AND o.status='FULFILLED'
              AND o.kind IN ('CREDIT_PACK','CUSTOM_CREDITS') AND o.amount_minor>0
              AND f.amount_minor=o.amount_minor AND f.currency=o.currency
              AND a.status='SUCCEEDED' FOR UPDATE OF o
            """),
                dict(org=org, order=order),
            )
            .mappings()
            .one_or_none()
        )
        if row is None or not isinstance(row["snapshot"], dict):
            raise LedgerConflict("Verified credit fulfillment required")
        units = row["snapshot"].get("credit_units")
        if type(units) is not int or not 0 < units <= 2**63 - 1:
            raise LedgerConflict("Invalid locked credit quantity")
        if row["kind"] == "CREDIT_PACK":
            try:
                version = UUID(str(row["snapshot"].get("pack_version_id")))
            except ValueError:
                raise LedgerConflict("Missing locked pack version") from None
            pack = conn.execute(
                text("""
                SELECT credit_units FROM commerce.credit_pack_versions
                WHERE id=:id AND status IN ('PUBLISHED','ARCHIVED')
                """),
                dict(id=version),
            ).scalar_one_or_none()
            if pack != units:
                raise LedgerConflict("Pack snapshot mismatch")
        key = f"purchase:{order}"
        prior = (
            conn.execute(
                text("""
            SELECT id,granted_units,payment_id,kind FROM commerce.credit_allocations
            WHERE org_id=:org AND source_key=:key
            """),
                dict(org=org, key=key),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if (
                prior["granted_units"] != units
                or prior["payment_id"] != row["payment_id"]
                or prior["kind"] != "PURCHASED"
            ):
                raise LedgerConflict("Conflicting purchase replay")
            return UUID(str(prior["id"]))
        now, allocation, op = _now(conn), uuid7(), uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.credit_allocations
            (id,org_id,wallet_id,kind,original_kind,funding_class,granted_units,issued_at,
             payment_id,source_key)
            VALUES (:id,:org,:wallet,'PURCHASED','PURCHASED','PAID',:units,:now,:payment,:key)
            """),
            dict(
                id=allocation,
                org=org,
                wallet=wallet,
                units=units,
                now=now,
                payment=row["payment_id"],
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
            op,
            0,
            "PURCHASE",
            "SOURCE",
            "AVAILABLE",
            units,
            now,
            "VERIFIED_CREDIT_PURCHASE",
            None,
        )
        _revision(conn, org)
        return allocation
