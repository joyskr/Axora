"""Synthetic full purchased-credit disputes with real PostgreSQL accounting."""

import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from threading import Barrier
from uuid import UUID, uuid7

import pytest
from sqlalchemy import text
from test_payment_coordinator import _deliver, _order, _sign
from test_postgres import _ledger_fixture
from test_postgres import database as database

from axora_api.commerce.chargebacks import VerifiedDispute, process_dispute_webhook
from axora_api.commerce.ledger import LedgerConflict, reserve_for_job, settle_job

pytestmark = pytest.mark.postgres


class SignedDispute:
    def verify(self, payload, signature):
        if not hmac.compare_digest(_sign(payload), signature):
            raise LedgerConflict("Invalid dispute signature")
        data = json.loads(payload)
        for name in ("provider_id", "org_id", "payment_id"):
            data[name] = UUID(data[name])
        return VerifiedDispute(**data)


def _send(conn, event, signature=None):
    payload = json.dumps(asdict(event), default=str, sort_keys=True).encode()
    return process_dispute_webhook(
        conn, SignedDispute(), payload, signature if signature is not None else _sign(payload)
    )


def _fund(conn):
    org, _, job = _ledger_fixture(conn, [])
    billing, provider = uuid7(), uuid7()
    conn.execute(
        text("""INSERT INTO commerce.billing_accounts(id,org_id,region,currency)
        VALUES (:id,:org,'IN','INR')"""),
        dict(id=billing, org=org),
    )
    conn.execute(
        text("""INSERT INTO commerce.payment_providers(id,code,enabled)
        VALUES (:id,:code,false)"""),
        dict(id=provider, code=str(provider)),
    )
    capture = _order(conn, org, billing, provider, units=1250)
    paid = _deliver(conn, capture)
    assert paid.disposition == "FULFILLED"
    event = VerifiedDispute(
        provider,
        str(uuid7()),
        org,
        paid.payment_id,
        capture.transaction_ref,
        str(uuid7()),
        100,
        "INR",
        "OPEN",
    )
    return org, billing, provider, job, event


def _balance(conn, payment):
    return conn.execute(
        text("""
        SELECT b.available_units,b.reserved_units,b.used_units,b.frozen_units,b.revoked_units
        FROM commerce.credit_balances b JOIN commerce.credit_allocations a
          ON a.org_id=b.org_id AND a.id=b.allocation_id
        WHERE a.payment_id=:payment
        """),
        dict(payment=payment),
    ).one()


def test_dispute_lost_preserves_usage_and_unrelated_credits(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, billing, provider, make_job, event = _fund(conn)
            job = make_job(500, independent=True)
            reserve_for_job(conn, org, job)
            other = _deliver(conn, _order(conn, org, billing, provider, units=700))
            assert other.disposition == "FULFILLED"
            with pytest.raises(LedgerConflict, match="Invalid dispute signature"):
                _send(conn, event, "bad")
            with pytest.raises(LedgerConflict, match="Full verified"):
                _send(conn, replace(event, amount_minor=50))
            with pytest.raises(LedgerConflict, match="Full verified"):
                _send(conn, replace(event, currency="USD"))
            dispute = _send(conn, event)
            assert _send(conn, event) == dispute
            assert _send(conn, replace(event, event_id=str(uuid7()))) == dispute
            assert _balance(conn, event.payment_id) == (0, 500, 0, 750, 0)
            with pytest.raises(LedgerConflict, match="Existing dispute"):
                _send(conn, replace(event, event_id=str(uuid7()), dispute_ref=str(uuid7())))
            with pytest.raises(LedgerConflict, match="Insufficient eligible"):
                reserve_for_job(conn, org, make_job(701))
            lost = replace(event, event_id=str(uuid7()), status="LOST")
            with pytest.raises(LedgerConflict, match="Active reservations"):
                _send(conn, lost)
            conn.execute(
                text("UPDATE jobs.generation_jobs SET status='FINALIZING' WHERE id=:id"),
                dict(id=job),
            )
            assert settle_job(conn, org, job, "PARTIAL", 200).charged == 200
            assert settle_job(conn, org, job, "PARTIAL", 200).charged == 200
            assert _balance(conn, event.payment_id) == (0, 0, 200, 1050, 0)
            assert _send(conn, lost) == dispute
            assert _send(conn, lost) == dispute
            assert _send(conn, replace(lost, event_id=str(uuid7()))) == dispute
            assert _send(conn, event) == dispute
            assert _balance(conn, event.payment_id) == (0, 0, 200, 0, 1050)
            assert _balance(conn, other.payment_id) == (700, 0, 0, 0, 0)
            assert conn.execute(
                text("SELECT status,deficit_units FROM commerce.chargebacks WHERE id=:id"),
                dict(id=dispute),
            ).one() == ("LOST", 200)
            assert conn.execute(
                text("""SELECT units,status FROM commerce.credit_financial_holds
                WHERE chargeback_id=:id"""),
                dict(id=dispute),
            ).one() == (1050, "REVOKED")
            with pytest.raises(LedgerConflict, match="Conflicting dispute outcome"):
                _send(conn, replace(lost, event_id=str(uuid7()), status="WON"))
            with pytest.raises(LedgerConflict, match="Conflicting provider dispute event"):
                _send(conn, replace(lost, status="WON"))
        finally:
            tx.rollback()


def test_dispute_won_releases_failed_job_hold(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, _, make_job, event = _fund(conn)
            job = make_job(1250)
            reserve_for_job(conn, org, job)
            dispute = _send(conn, event)
            assert _balance(conn, event.payment_id) == (0, 1250, 0, 0, 0)
            conn.execute(
                text("UPDATE jobs.generation_jobs SET status='FINALIZING' WHERE id=:id"),
                dict(id=job),
            )
            assert settle_job(conn, org, job, "FAILED", 0).status == "RESTORED"
            assert _balance(conn, event.payment_id) == (0, 0, 0, 1250, 0)
            won = replace(event, event_id=str(uuid7()), status="WON")
            assert _send(conn, won) == dispute
            assert _send(conn, won) == dispute
            assert _balance(conn, event.payment_id) == (1250, 0, 0, 0, 0)
            assert reserve_for_job(conn, org, make_job(1250)).units == 1250
        finally:
            tx.rollback()


def test_concurrent_dispute_open_once(database):
    _, engine = database
    with engine.begin() as conn:
        org, _, _, _, event = _fund(conn)
    barrier = Barrier(2)

    def open_dispute(_):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            return _send(conn, event)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(open_dispute, range(2)))
    assert results[0] == results[1]
    with engine.begin() as conn:
        assert _balance(conn, event.payment_id) == (0, 0, 0, 1250, 0)
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.chargebacks WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 1
        )
