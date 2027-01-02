"""Synthetic, signed capture events against isolated PostgreSQL; no gateway calls."""

import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from threading import Barrier
from uuid import UUID, uuid7

import pytest
from sqlalchemy import text
from test_postgres import _ledger_fixture
from test_postgres import database as database

from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.payment_coordinator import VerifiedCapture, process_capture_webhook

pytestmark = pytest.mark.postgres

# Test-only adapter and synthetic secret. This is not a provider webhook protocol.
_TEST_KEY = b"axora-fixture-only-not-a-provider-secret"


class SignedFixture:
    def __init__(self, provider):
        self.provider = provider

    def verify(self, payload, signature):
        if not hmac.compare_digest(_sign(payload), signature):
            raise LedgerConflict("Invalid fixture signature")
        data = json.loads(payload)
        for name in ("provider_id", "org_id", "order_id", "attempt_id"):
            data[name] = UUID(data[name])
        if data["provider_id"] != self.provider:
            raise LedgerConflict("Wrong fixture provider")
        return VerifiedCapture(**data)


def _sign(payload):
    return hmac.new(_TEST_KEY, payload, hashlib.sha256).hexdigest()


def _payload(event):
    return json.dumps(asdict(event), default=str, sort_keys=True).encode()


def _deliver(conn, event):
    payload = _payload(event)
    return process_capture_webhook(conn, SignedFixture(event.provider_id), payload, _sign(payload))


def _setup(conn):
    org, _, _ = _ledger_fixture(conn, [])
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
    return org, billing, provider


def _attempt(conn, org, provider, order, *, status="PENDING"):
    attempt = uuid7()
    ref = str(uuid7())
    conn.execute(
        text("""INSERT INTO commerce.payment_attempts
        (id,org_id,order_id,provider_id,provider_ref,status)
        VALUES (:id,:org,:order,:provider,:ref,:status)"""),
        dict(id=attempt, org=org, order=order, provider=provider, ref=ref, status=status),
    )
    return VerifiedCapture(
        provider, str(uuid7()), org, order, attempt, ref, str(uuid7()), 100, "INR"
    )


def _order(conn, org, billing, provider, *, units=1250, expired=False, status="PENDING"):
    order = uuid7()
    conn.execute(
        text("""INSERT INTO commerce.purchase_orders
        (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
        VALUES (:id,:org,:billing,'CUSTOM_CREDITS',:status,100,'INR',
                CAST(:snapshot AS jsonb),clock_timestamp()+:seconds*interval '1 second')"""),
        dict(
            id=order,
            org=org,
            billing=billing,
            status=status,
            snapshot=json.dumps({"credit_units": units}),
            seconds=-60 if expired else 3600,
        ),
    )
    return _attempt(conn, org, provider, order)


def test_verified_capture_replay_and_reconciliation(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, billing, provider = _setup(conn)
            event = _order(conn, org, billing, provider)
            payload = _payload(event)
            with pytest.raises(LedgerConflict, match="Invalid fixture signature"):
                process_capture_webhook(conn, SignedFixture(provider), payload, "invalid")
            with pytest.raises(LedgerConflict, match="correlation"):
                _deliver(conn, replace(event, provider_order_ref="unknown"))
            other, other_billing, _ = _setup(conn)
            with pytest.raises(LedgerConflict, match="correlation"):
                _deliver(conn, replace(event, org_id=other))
            assert (
                conn.execute(
                    text("""SELECT count(*) FROM commerce.payment_events
                    WHERE provider_id=:provider"""),
                    dict(provider=provider),
                ).scalar_one()
                == 0
            )

            result = _deliver(conn, event)
            assert result.disposition == "FULFILLED"
            assert _deliver(conn, event) == result
            assert _deliver(conn, replace(event, event_id=str(uuid7()))) == result
            with pytest.raises(LedgerConflict, match="Conflicting provider event"):
                _deliver(conn, replace(event, amount_minor=99))
            with pytest.raises(LedgerConflict, match="Conflicting provider transaction"):
                _deliver(conn, replace(event, event_id=str(uuid7()), amount_minor=99))
            other_order = _order(conn, other, other_billing, provider)
            with pytest.raises(LedgerConflict, match="Conflicting provider transaction"):
                _deliver(conn, replace(other_order, transaction_ref=event.transaction_ref))
            extra = _attempt(conn, org, provider, event.order_id)
            wrong_amount = replace(_order(conn, org, billing, provider), amount_minor=99)
            wrong_currency = replace(_order(conn, org, billing, provider), currency="USD")
            cases = [
                (extra, "EXTRA_CAPTURE", "FULFILLED"),
                (wrong_amount, "CAPTURE_AMOUNT_OR_CURRENCY_MISMATCH", "PENDING"),
                (wrong_currency, "CAPTURE_AMOUNT_OR_CURRENCY_MISMATCH", "PENDING"),
                (_order(conn, org, billing, provider, expired=True), "ORDER_EXPIRED", "EXPIRED"),
                (
                    _order(conn, org, billing, provider, status="CANCELLED"),
                    "ORDER_NOT_PENDING",
                    "CANCELLED",
                ),
                (_order(conn, org, billing, provider, units=0), "FULFILLMENT_BLOCKED", "PENDING"),
            ]
            for capture, reason, status in cases:
                rejected = _deliver(conn, capture)
                assert rejected.disposition == "RECONCILIATION_REQUIRED"
                assert _deliver(conn, capture) == rejected
                assert _deliver(conn, replace(capture, event_id=str(uuid7()))) == rejected
                assert conn.execute(
                    text("""SELECT status,reason FROM commerce.reconciliation_records
                    WHERE org_id=:org AND payment_id=:payment"""),
                    dict(org=org, payment=rejected.payment_id),
                ).one() == ("OPEN", reason)
                assert (
                    conn.execute(
                        text("SELECT status FROM commerce.purchase_orders WHERE id=:order"),
                        dict(order=capture.order_id),
                    ).scalar_one()
                    == status
                )
                assert (
                    conn.execute(
                        text("SELECT status FROM commerce.payment_attempts WHERE id=:attempt"),
                        dict(attempt=capture.attempt_id),
                    ).scalar_one()
                    == "SUCCEEDED"
                )
            assert conn.execute(
                text("""SELECT granted_units,payment_id FROM commerce.credit_allocations
                WHERE org_id=:org"""),
                dict(org=org),
            ).one() == (1250, result.payment_id)
            assert (
                conn.execute(
                    text("SELECT count(*) FROM commerce.order_fulfillments WHERE org_id=:org"),
                    dict(org=org),
                ).scalar_one()
                == 1
            )
            assert (
                conn.execute(
                    text("""SELECT count(*) FROM commerce.payment_events
                    WHERE provider_id=:provider AND processed_at IS NULL"""),
                    dict(provider=provider),
                ).scalar_one()
                == 0
            )
        finally:
            tx.rollback()


def test_concurrent_verified_captures_one_fulfillment(database):
    _, engine = database
    with engine.begin() as conn:
        org, billing, provider = _setup(conn)
        first = _order(conn, org, billing, provider)
        second = _attempt(conn, org, provider, first.order_id)
    barrier = Barrier(2)

    def deliver(event):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            return _deliver(conn, event)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(deliver, (first, second)))
    assert sorted(r.disposition for r in results) == ["FULFILLED", "RECONCILIATION_REQUIRED"]
    with engine.begin() as conn:
        assert _deliver(conn, first) == results[0]
        assert _deliver(conn, second) == results[1]
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.payment_transactions WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 2
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.order_fulfillments WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 1
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.credit_allocations WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 1
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.reconciliation_records WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 1
        )


def test_verified_subscription_and_upgrade_capture(database):
    from axora_api.commerce.subscription_lifecycle import _latest, quote_change
    from axora_api.commerce.upgrade_orders import prepare_upgrade_order

    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, billing, provider = _setup(conn)
            conn.execute(
                text("""INSERT INTO assets.storage_usage
                (org_id,used_bytes,reserved_bytes,quota_bytes)
                VALUES (:org,0,0,1000)"""),
                dict(org=org),
            )

            def plan(amount, units, quota):
                tier, version, price = uuid7(), uuid7(), uuid7()
                entitlements = {
                    "model_version_ids": [],
                    "generator_types": ["TEXT_TO_IMAGE"],
                    "max_concurrent_jobs": 1,
                    "max_paid_outputs": 2,
                    "storage_quota_bytes": quota,
                    "media_retention_seconds": 86400,
                    "queue_weight": 1,
                    "max_resolution_pixels": 1000000,
                    "max_video_duration_ms": 1000,
                }
                conn.execute(
                    text("""INSERT INTO commerce.subscription_plans(id,code,name)
                    VALUES (:id,:code,'Synthetic paid')"""),
                    dict(id=tier, code=str(tier)),
                )
                conn.execute(
                    text("""INSERT INTO commerce.plan_versions
                    (id,plan_id,version,display_name,entitlements,allocation_frequency,
                     allocation_units)
                    VALUES (:id,:tier,1,'Synthetic paid',CAST(:e AS jsonb),'MONTHLY',:units)"""),
                    dict(id=version, tier=tier, e=json.dumps(entitlements), units=units),
                )
                conn.execute(
                    text("""INSERT INTO commerce.plan_prices
                    (id,plan_version_id,region,currency,billing_interval,amount_minor,tax_inclusive)
                    VALUES (:id,:v,'IN','INR','MONTHLY',:amount,true)"""),
                    dict(id=price, v=version, amount=amount),
                )
                conn.execute(
                    text("""UPDATE commerce.plan_versions SET status='PUBLISHED',
                    published_at=now(),effective_at=now() WHERE id=:id"""),
                    dict(id=version),
                )
                return version, price

            version, price = plan(100, 1000, 10000)
            higher, higher_price = plan(200, 2000, 20000)
            order = uuid7()
            conn.execute(
                text("""INSERT INTO commerce.purchase_orders
                (id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
                VALUES (:id,:org,:billing,'SUBSCRIPTION','PENDING',100,'INR',
                        CAST(:snapshot AS jsonb),clock_timestamp()+interval '1 hour')"""),
                dict(
                    id=order,
                    org=org,
                    billing=billing,
                    snapshot=json.dumps(dict(plan_version_id=str(version), price_id=str(price))),
                ),
            )
            event = _attempt(conn, org, provider, order)
            result = _deliver(conn, event)
            assert result.disposition == "FULFILLED"
            assert _deliver(conn, event) == result
            initial = _latest(conn, org)
            assert initial["plan_version_id"] == version
            quote = quote_change(conn, org, higher, higher_price, "UPGRADE")
            upgrade = prepare_upgrade_order(conn, org, UUID(str(quote["id"])), tax_minor=0)
            upgraded = replace(
                _attempt(conn, org, provider, upgrade), amount_minor=int(quote["amount_minor"])
            )
            upgrade_result = _deliver(conn, upgraded)
            assert upgrade_result.disposition == "FULFILLED"
            assert _deliver(conn, upgraded) == upgrade_result
            current = _latest(conn, org)
            assert current["plan_version_id"] == higher
            assert current["period_id"] == order
            assert current["billing_anchor"] == initial["billing_anchor"]
            assert current["auto_renew"] is False
            assert conn.execute(
                text("""SELECT payment_id,granted_units FROM commerce.credit_allocations
                WHERE org_id=:org ORDER BY issued_at"""),
                dict(org=org),
            ).all() == [
                (result.payment_id, 1000),
                (upgrade_result.payment_id, quote["extra_credit_units"]),
            ]
        finally:
            tx.rollback()
