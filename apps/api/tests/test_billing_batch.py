"""Backend-only billing batch tests with synthetic financial evidence."""

import hashlib
from dataclasses import replace
from datetime import timedelta
from uuid import uuid7

import pytest
from sqlalchemy import text
from test_chargebacks import _send
from test_postgres import database as database
from test_purchase_orders import _catalog
from test_reconciliation import _finance_user, _refund_event
from test_subscription_checkout import _capture, _paid, _start

from axora_api.commerce.billing_maintenance import maintain_billing
from axora_api.commerce.chargebacks import VerifiedDispute
from axora_api.commerce.incentives import (
    coupon_discount,
    evaluate_trial,
    issue_authorized_promotion,
)
from axora_api.commerce.invoices import prepare_invoice, record_full_credit_note, record_invoice
from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.purchase_orders import create_catalog_order, create_renewal_order
from axora_api.commerce.reconciliation import (
    VerifiedRefund,
    approve_exception_refund,
    prepare_refund_submission,
    reject_exception_refund,
    request_funded_refund,
)

pytestmark = pytest.mark.postgres


def _purchase(conn):
    org, owner, provider, pack, tax, expires = _catalog(conn)
    order = create_catalog_order(
        conn, org, owner, "batch-catalog", "CREDIT_PACK", pack, tax, expires
    )
    conn.execute(
        text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
        dict(id=provider),
    )
    attempt = _start(conn, org, owner, provider, order, 110)
    result = _capture(conn, org, provider, order, attempt, 110)
    assert result.disposition == "FULFILLED"
    transaction_ref = conn.execute(
        text("SELECT provider_transaction_ref FROM commerce.payment_transactions WHERE id=:id"),
        dict(id=result.payment_id),
    ).scalar_one()
    return org, owner, provider, order, result.payment_id, transaction_ref


def _balance(conn, payment):
    return conn.execute(
        text("""
        SELECT b.available_units,b.frozen_units,b.revoked_units
        FROM commerce.credit_balances b JOIN commerce.credit_allocations a
          ON a.org_id=b.org_id AND a.id=b.allocation_id WHERE a.payment_id=:id
        """),
        dict(id=payment),
    ).one()


def test_funded_refund_and_invoice_credit_note(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, provider, order, payment, ref = _purchase(conn)
            finance = _finance_user(conn)
            draft = prepare_invoice(
                conn,
                org,
                order,
                f"TEST-{order}",
                {"issuer": "Test issuer", "customer": "Test user"},
            )
            digest = hashlib.sha256(draft.pdf).hexdigest()
            object_key = f"invoices/{org}/{order}/{digest}.pdf"
            assert draft.pdf.startswith(b"%PDF-1.4")
            assert (draft.net_minor, draft.tax_minor, draft.total_minor) == (100, 10, 110)
            with pytest.raises(LedgerConflict, match="artifact evidence"):
                record_invoice(
                    conn, org, draft, verified_object_key=object_key, verified_sha256="bad"
                )
            invoice = record_invoice(
                conn, org, draft, verified_object_key=object_key, verified_sha256=digest
            )
            assert (
                record_invoice(
                    conn, org, draft, verified_object_key=object_key, verified_sha256=digest
                )
                == invoice
            )
            with pytest.raises(LedgerConflict, match="exceptional refund reason"):
                request_funded_refund(
                    conn, org, finance, payment, "funded-request", "VOLUNTARY", "No"
                )
            case, refund = request_funded_refund(
                conn, org, finance, payment, "funded-request", "PAYMENT_ERROR", "Reviewed error"
            )
            assert request_funded_refund(
                conn, org, finance, payment, "funded-request", "PAYMENT_ERROR", "Reviewed error"
            ) == (case, refund)
            assert _balance(conn, payment) == (0, 1250, 0)
            assert (
                approve_exception_refund(
                    conn, org, finance, case, refund, "funded-approve", "Reviewed"
                )
                == refund
            )
            assert prepare_refund_submission(conn, org, case, refund) == refund
            with pytest.raises(LedgerConflict, match="after submission"):
                reject_exception_refund(conn, org, finance, case, refund, "funded-reject", "Reject")
            event = VerifiedRefund(
                provider, str(uuid7()), org, refund, payment, ref, str(uuid7()), 110, "INR"
            )
            assert _refund_event(conn, event) == refund
            assert _refund_event(conn, event) == refund
            assert _balance(conn, payment) == (0, 0, 1250)
            note = record_full_credit_note(conn, org, invoice, refund, f"TEST-CN-{refund}")
            assert record_full_credit_note(conn, org, invoice, refund, f"TEST-CN-{refund}") == note
            assert conn.execute(
                text("SELECT total_minor,tax_minor FROM commerce.invoices WHERE id=:id"),
                dict(id=invoice),
            ).one() == (110, 10)
            assert conn.execute(
                text("SELECT amount_minor,currency FROM commerce.credit_notes WHERE id=:id"),
                dict(id=note),
            ).one() == (110, "INR")
        finally:
            tx.rollback()


def test_reject_funded_refund_releases_unused_credits(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, _, _, payment, _ = _purchase(conn)
            finance = _finance_user(conn)
            case, refund = request_funded_refund(
                conn, org, finance, payment, "funded-request", "PAYMENT_ERROR", "Review"
            )
            assert _balance(conn, payment) == (0, 1250, 0)
            assert (
                reject_exception_refund(
                    conn, org, finance, case, refund, "funded-reject", "Not eligible"
                )
                == refund
            )
            assert _balance(conn, payment) == (1250, 0, 0)
            assert (
                reject_exception_refund(
                    conn, org, finance, case, refund, "funded-reject", "Not eligible"
                )
                == refund
            )
        finally:
            tx.rollback()


def test_billing_maintenance_protects_inflight_renewal(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, actor, provider, tax, expires, period, price, *_ = _paid(conn)
            order = create_renewal_order(
                conn, org, actor, "batch-renewal", period, price, tax, expires
            )
            assert (
                maintain_billing(conn, org, grace_duration=timedelta(days=2)).subscription_action
                == "RENEWAL_RECONCILIATION"
            )
            attempt = _start(conn, org, actor, provider, order, 110)
            assert _capture(conn, org, provider, order, attempt, 110).disposition == "FULFILLED"
            assert (
                maintain_billing(conn, org, grace_duration=timedelta(days=2)).subscription_action
                == "FUNDED_CYCLE"
            )
            assert (
                maintain_billing(conn, org, grace_duration=timedelta(days=2)).subscription_action
                == "FUNDED_CYCLE"
            )
        finally:
            tx.rollback()


def test_authorized_promotion_segregation_and_policy_math(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, owner, _, _, _, _ = _purchase(conn)
            now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
            conn.execute(
                text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"), dict(id=owner)
            )
            campaign, grant = uuid7(), uuid7()
            conn.execute(
                text("""INSERT INTO commerce.promotional_campaigns
                (id,version,code,enabled,rules,budget_units,starts_at,ends_at)
                VALUES (:id,1,:code,true,'{}',100,:now,:end)"""),
                dict(id=campaign, code=str(campaign), now=now, end=now + timedelta(days=2)),
            )
            conn.execute(
                text("""UPDATE commerce.promotional_campaigns SET status='PUBLISHED',
                effective_at=:now,published_at=:now WHERE id=:id"""),
                dict(now=now, id=campaign),
            )
            conn.execute(
                text("""INSERT INTO commerce.promotion_grants
                (id,org_id,user_id,campaign_id,eligibility_key,units,granted_at)
                VALUES (:id,:org,:user,:campaign,:key,50,:now)"""),
                dict(id=grant, org=org, user=owner, campaign=campaign, key=str(grant), now=now),
            )
            expires = now + timedelta(hours=24)
            allocation = issue_authorized_promotion(conn, org, grant, expires_at=expires)
            assert issue_authorized_promotion(conn, org, grant, expires_at=expires) == allocation
            assert conn.execute(
                text("""SELECT funding_class,granted_units FROM commerce.credit_allocations
                WHERE id=:id"""),
                dict(id=allocation),
            ).one() == ("PROMOTIONAL", 50)
            assert coupon_discount(110, basis_points=1000) == 11
            assert coupon_discount(110, fixed_minor=10) == 10
            args = dict(
                activated_at=now,
                now=now,
                verified_new_user=True,
                already_reserved_or_used=False,
                model_eligible=True,
                output_count=1,
                budget_minor=100,
                committed_minor=90,
                cost_minor=10,
            )
            assert evaluate_trial(**args).expires_at == expires
            with pytest.raises(LedgerConflict, match="Trial ineligible"):
                evaluate_trial(**{**args, "cost_minor": 11})
            with pytest.raises(LedgerConflict, match="Trial ineligible"):
                evaluate_trial(**{**args, "output_count": 2})
        finally:
            tx.rollback()


def test_failed_funded_refund_releases_only_on_verified_final_failure(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, provider, _, payment, ref = _purchase(conn)
            finance = _finance_user(conn)
            case, refund = request_funded_refund(
                conn, org, finance, payment, "funded-request", "PAYMENT_ERROR", "Review"
            )
            approve_exception_refund(conn, org, finance, case, refund, "funded-approve", "Review")
            prepare_refund_submission(conn, org, case, refund)
            event = VerifiedRefund(
                provider,
                str(uuid7()),
                org,
                refund,
                payment,
                ref,
                str(uuid7()),
                110,
                "INR",
                "FAILED_NO_SETTLEMENT",
            )
            with pytest.raises(LedgerConflict, match="Invalid refund signature"):
                _refund_event(conn, event, signature="unverified")
            assert _balance(conn, payment) == (0, 1250, 0)
            assert _refund_event(conn, event) == refund
            assert _refund_event(conn, event) == refund
            assert _balance(conn, payment) == (1250, 0, 0)
            assert (
                conn.execute(
                    text("SELECT status FROM commerce.refunds WHERE id=:id"), dict(id=refund)
                ).scalar_one()
                == "FAILED"
            )
            with pytest.raises(LedgerConflict, match="Conflicting"):
                _refund_event(
                    conn,
                    VerifiedRefund(
                        provider,
                        str(uuid7()),
                        org,
                        refund,
                        payment,
                        ref,
                        event.refund_ref,
                        110,
                        "INR",
                    ),
                )
        finally:
            tx.rollback()


def test_dispute_after_verified_refund_failure(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, provider, _, payment, ref = _purchase(conn)
            finance = _finance_user(conn)
            case, refund = request_funded_refund(
                conn, org, finance, payment, "funded-request", "PAYMENT_ERROR", "Review"
            )
            approve_exception_refund(conn, org, finance, case, refund, "funded-approve", "Review")
            prepare_refund_submission(conn, org, case, refund)
            dispute = VerifiedDispute(
                provider, str(uuid7()), org, payment, ref, str(uuid7()), 110, "INR", "OPEN"
            )
            with pytest.raises(LedgerConflict, match="Refund or derived"):
                _send(conn, dispute)
            failure = VerifiedRefund(
                provider,
                str(uuid7()),
                org,
                refund,
                payment,
                ref,
                str(uuid7()),
                110,
                "INR",
                "FAILED_NO_SETTLEMENT",
            )
            assert _refund_event(conn, failure) == refund
            opened = _send(conn, dispute)
            assert _send(conn, dispute) == opened
            assert _balance(conn, payment) == (0, 1250, 0)
            assert _refund_event(conn, failure) == refund
            lost = replace(dispute, event_id=str(uuid7()), status="LOST")
            assert _send(conn, lost) == opened
            assert _balance(conn, payment) == (0, 0, 1250)
        finally:
            tx.rollback()


def test_funded_refund_retry_requires_verified_failed_predecessor(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, _, provider, _, payment, ref = _purchase(conn)
            finance = _finance_user(conn)
            case, refund = request_funded_refund(
                conn, org, finance, payment, "funded-first", "PAYMENT_ERROR", "Review"
            )
            approve_exception_refund(conn, org, finance, case, refund, "funded-approve", "Review")
            prepare_refund_submission(conn, org, case, refund)
            with pytest.raises(LedgerConflict):
                request_funded_refund(
                    conn,
                    org,
                    finance,
                    payment,
                    "funded-retry",
                    "PAYMENT_ERROR",
                    "Retry",
                    retry_failed=refund,
                )
            failure = VerifiedRefund(
                provider,
                str(uuid7()),
                org,
                refund,
                payment,
                ref,
                str(uuid7()),
                110,
                "INR",
                "FAILED_NO_SETTLEMENT",
            )
            assert _refund_event(conn, failure) == refund
            with pytest.raises(LedgerConflict, match="Existing refund"):
                request_funded_refund(
                    conn, org, finance, payment, "unlinked-retry", "PAYMENT_ERROR", "Retry"
                )

            def retry():
                return request_funded_refund(
                    conn,
                    org,
                    finance,
                    payment,
                    "funded-retry",
                    "PAYMENT_ERROR",
                    "Retry",
                    retry_failed=refund,
                )

            case2, refund2 = retry()
            assert refund2 != refund and case2 != case
            assert retry() == (case2, refund2)
            assert _balance(conn, payment) == (0, 1250, 0)
            assert _refund_event(conn, failure) == refund
            with pytest.raises(LedgerConflict, match="Conflicting"):
                _refund_event(conn, replace(failure, event_id=str(uuid7()), outcome="COMPLETED"))
            assert _balance(conn, payment) == (0, 1250, 0)
            approve_exception_refund(
                conn, org, finance, case2, refund2, "funded-approve2", "Review"
            )
            prepare_refund_submission(conn, org, case2, refund2)
            success = replace(
                failure,
                event_id=str(uuid7()),
                refund_id=refund2,
                refund_ref=str(uuid7()),
                outcome="COMPLETED",
            )
            assert _refund_event(conn, success) == refund2
            assert _refund_event(conn, success) == refund2
            assert _refund_event(conn, failure) == refund
            assert _balance(conn, payment) == (0, 0, 1250)
        finally:
            tx.rollback()
