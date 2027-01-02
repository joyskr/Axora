"""Synthetic reconciliation and verified refund evidence; no payment network."""

import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid7

import pytest
from sqlalchemy import text
from test_payment_coordinator import _attempt, _deliver, _order, _setup, _sign
from test_postgres import _insert_project_owner
from test_postgres import database as database

from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.reconciliation import (
    VerifiedRefund,
    approve_exception_refund,
    close_zero_capture,
    prepare_refund_submission,
    process_refund_webhook,
    request_exception_refund,
)
from axora_api.errors import ApiError
from axora_api.identity.access_tokens import AccessClaims
from axora_api.identity.session_store import start_proven_mfa_session

pytestmark = pytest.mark.postgres


def _finance_user(conn, role="FINANCE_ADMIN"):
    user, _ = _insert_project_owner(conn)
    conn.execute(text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"), dict(id=user))
    conn.execute(
        text("""INSERT INTO iam.mfa_factors(id,user_id,kind,secret_ref,verified_at)
        VALUES (:id,:user,'TOTP','synthetic-reconciliation-factor',now())"""),
        dict(id=uuid7(), user=user),
    )
    session = start_proven_mfa_session(conn, user_id=user)
    assert session is not None
    conn.execute(
        text("INSERT INTO iam.user_roles(user_id,role_code) VALUES (:id,:role)"),
        dict(id=user, role=role),
    )
    return AccessClaims(user, session.session_id, session.family_expires_at)


def _case(conn, event):
    result = _deliver(conn, event)
    assert result.disposition == "RECONCILIATION_REQUIRED"
    case = conn.execute(
        text("SELECT id FROM commerce.reconciliation_records WHERE payment_id=:payment"),
        dict(payment=result.payment_id),
    ).scalar_one()
    return case, result.payment_id


class SignedRefund:
    def verify(self, payload, signature):
        if not hmac.compare_digest(_sign(payload), signature):
            raise LedgerConflict("Invalid refund signature")
        data = json.loads(payload)
        for name in ("provider_id", "org_id", "refund_id", "payment_id"):
            data[name] = UUID(data[name])
        return VerifiedRefund(**data)


def _refund_event(conn, event, signature=None):
    payload = json.dumps(asdict(event), default=str, sort_keys=True).encode()
    return process_refund_webhook(
        conn, SignedRefund(), payload, signature if signature is not None else _sign(payload)
    )


def test_verified_extra_capture_refund_preserves_paid_credits(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, billing, provider = _setup(conn)
            finance = _finance_user(conn)
            support = _finance_user(conn, "SUPPORT_AGENT")
            initial = _order(conn, org, billing, provider)
            success = _deliver(conn, initial)
            assert success.disposition == "FULFILLED"
            extra = _attempt(conn, org, provider, initial.order_id)
            case, payment = _case(conn, extra)
            other, _, _ = _setup(conn)
            with pytest.raises(ApiError) as exc:
                request_exception_refund(conn, org, support, case, "refund-request", "Duplicate")
            assert exc.value.status == 403
            with pytest.raises(LedgerConflict, match="Expired finance"):
                request_exception_refund(
                    conn,
                    org,
                    replace(finance, expires_at=finance.expires_at - timedelta(days=90)),
                    case,
                    "refund-request",
                    "Duplicate",
                )
            with pytest.raises(LedgerConflict, match="unavailable"):
                request_exception_refund(conn, other, finance, case, "refund-request", "Duplicate")
            with pytest.raises(LedgerConflict, match="zero-value"):
                close_zero_capture(conn, org, finance, case, "zero-close", "Not zero")
            refund = request_exception_refund(
                conn, org, finance, case, "refund-request", "Verified duplicate"
            )
            assert (
                request_exception_refund(
                    conn, org, finance, case, "refund-request", "Verified duplicate"
                )
                == refund
            )
            with pytest.raises(LedgerConflict, match="already requested"):
                request_exception_refund(conn, org, finance, case, "other-request", "Duplicate")
            with pytest.raises(LedgerConflict, match="idempotency"):
                request_exception_refund(conn, org, finance, case, "refund-request", "Changed")
            with pytest.raises(LedgerConflict, match="Approved unresolved"):
                prepare_refund_submission(conn, org, case, refund)
            assert (
                approve_exception_refund(
                    conn, org, finance, case, refund, "refund-approve", "Reviewed duplicate"
                )
                == refund
            )
            assert (
                approve_exception_refund(
                    conn, org, finance, case, refund, "refund-approve", "Reviewed duplicate"
                )
                == refund
            )
            event = VerifiedRefund(
                provider,
                str(uuid7()),
                org,
                refund,
                payment,
                extra.transaction_ref,
                str(uuid7()),
                100,
                "INR",
            )
            with pytest.raises(LedgerConflict, match="not prepared"):
                _refund_event(conn, event)
            assert prepare_refund_submission(conn, org, case, refund) == refund
            assert prepare_refund_submission(conn, org, case, refund) == refund
            with pytest.raises(LedgerConflict, match="Invalid refund signature"):
                _refund_event(conn, event, "invalid")
            with pytest.raises(LedgerConflict, match="differs"):
                _refund_event(conn, replace(event, amount_minor=99))
            with pytest.raises(LedgerConflict, match="differs"):
                _refund_event(conn, replace(event, currency="USD"))
            with pytest.raises(LedgerConflict, match="correlation"):
                _refund_event(conn, replace(event, payment_id=success.payment_id))
            assert _refund_event(conn, event) == refund
            assert _refund_event(conn, event) == refund
            assert _refund_event(conn, replace(event, event_id=str(uuid7()))) == refund
            with pytest.raises(LedgerConflict, match="Conflicting verified refund event"):
                _refund_event(conn, replace(event, refund_ref=str(uuid7())))
            assert conn.execute(
                text("""SELECT status,reason_code,amount_minor,approved_by,provider_ref
                FROM commerce.refunds WHERE id=:id"""),
                dict(id=refund),
            ).one() == ("COMPLETED", "DUPLICATE_PAYMENT", 100, finance.user_id, event.refund_ref)
            assert conn.execute(
                text("""SELECT status,resolved_at IS NOT NULL FROM commerce.reconciliation_records
                WHERE id=:case"""),
                dict(case=case),
            ).one() == ("RESOLVED", True)
            assert conn.execute(
                text("""SELECT granted_units,payment_id FROM commerce.credit_allocations
                WHERE org_id=:org"""),
                dict(org=org),
            ).one() == (1250, success.payment_id)
            assert _deliver(conn, extra).payment_id == payment
            assert (
                conn.execute(
                    text("""SELECT count(*) FROM ops.audit_logs
                    WHERE org_id=:org AND target_id=:case"""),
                    dict(org=org, case=case),
                ).scalar_one()
                == 4
            )
        finally:
            tx.rollback()


def test_zero_capture_and_disputed_refund_rejection(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, billing, provider = _setup(conn)
            finance = _finance_user(conn)
            zero = replace(_order(conn, org, billing, provider), amount_minor=0)
            case, _ = _case(conn, zero)
            with pytest.raises(LedgerConflict, match="unavailable"):
                request_exception_refund(conn, org, finance, case, "zero-request", "Zero")
            assert close_zero_capture(conn, org, finance, case, "zero-close", "No funds") == case
            assert close_zero_capture(conn, org, finance, case, "zero-close", "No funds") == case
            with pytest.raises(LedgerConflict, match="already resolved"):
                close_zero_capture(conn, org, finance, case, "other-close", "No funds")
            late = _order(conn, org, billing, provider, expired=True)
            case, payment = _case(conn, late)
            conn.execute(
                text("""INSERT INTO commerce.chargebacks
                (id,org_id,payment_id,provider_dispute_ref,status,amount_minor)
                VALUES (:id,:org,:payment,:ref,'OPEN',100)"""),
                dict(id=uuid7(), org=org, payment=payment, ref=str(uuid7())),
            )
            with pytest.raises(LedgerConflict, match="disputed payment"):
                request_exception_refund(conn, org, finance, case, "dispute-refund", "Disputed")
            assert (
                conn.execute(
                    text("SELECT count(*) FROM commerce.refunds WHERE org_id=:org"), dict(org=org)
                ).scalar_one()
                == 0
            )
        finally:
            tx.rollback()


def test_concurrent_exception_refund_request(database):
    _, engine = database
    with engine.begin() as conn:
        org, billing, provider = _setup(conn)
        finance = _finance_user(conn)
        case, payment = _case(conn, _order(conn, org, billing, provider, expired=True))
    barrier = Barrier(2)

    def start(_):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            return request_exception_refund(conn, org, finance, case, "refund-race", "Late capture")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, range(2)))
    assert results[0] == results[1]
    with engine.begin() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.refunds WHERE org_id=:org AND payment_id=:p"),
                dict(org=org, p=payment),
            ).scalar_one()
            == 1
        )
