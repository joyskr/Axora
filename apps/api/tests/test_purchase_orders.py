"""Internal catalog and checkout tests; all prices and provider data are synthetic."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from uuid import uuid7

import pytest
from sqlalchemy import text
from test_payment_coordinator import _deliver, _setup
from test_postgres import database as database

from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.payment_coordinator import VerifiedCapture
from axora_api.commerce.purchase_orders import (
    TaxAssessment,
    bind_provider_checkout,
    create_catalog_order,
    prepare_checkout,
)

pytestmark = pytest.mark.postgres


def _catalog(conn):
    org, billing, provider = _setup(conn)
    actor = conn.execute(
        text("SELECT owner_user_id FROM iam.organizations WHERE id=:org"), dict(org=org)
    ).scalar_one()
    pack, version, rule = uuid7(), uuid7(), uuid7()
    conn.execute(
        text("INSERT INTO commerce.credit_packs(id,code) VALUES (:id,:code)"),
        dict(id=pack, code=str(pack)),
    )
    conn.execute(
        text("""INSERT INTO commerce.credit_pack_versions
        (id,pack_id,version,credit_units,amount_minor,currency,region)
        VALUES (:id,:pack,1,1250,100,'INR','IN')"""),
        dict(id=version, pack=pack),
    )
    conn.execute(
        text("""UPDATE commerce.credit_pack_versions SET status='PUBLISHED',
        published_at=now(),effective_at=now() WHERE id=:id"""),
        dict(id=version),
    )
    conn.execute(
        text("""INSERT INTO commerce.tax_rules(id,jurisdiction,version,rules)
        VALUES (:id,:jurisdiction,1,'{}')"""),
        dict(id=rule, jurisdiction=str(rule)),
    )
    conn.execute(
        text("""UPDATE commerce.tax_rules SET status='PUBLISHED',
        published_at=now(),effective_at=now() WHERE id=:id"""),
        dict(id=rule),
    )
    expires = conn.execute(text("SELECT clock_timestamp()")).scalar_one() + timedelta(minutes=5)
    tax = TaxAssessment(rule, "INR", False, 100, 10)
    return org, actor, provider, version, tax, expires


def test_locked_catalog_checkout_capture(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, actor, provider, version, tax, expires = _catalog(conn)
            key = "catalog-order-1"

            def create(assessment=tax, selection=version, request_key=key, user=actor):
                return create_catalog_order(
                    conn, org, user, request_key, "CREDIT_PACK", selection, assessment, expires
                )

            with pytest.raises(LedgerConflict, match="Active owner"):
                create(user=uuid7())
            with pytest.raises(LedgerConflict, match="Tax assessment"):
                create(assessment=replace(tax, net_minor=90))
            with pytest.raises(LedgerConflict, match="Published tax rule"):
                create(assessment=replace(tax, rule_id=uuid7()))
            order = create()
            assert create() == order
            with pytest.raises(LedgerConflict, match="idempotency"):
                create(selection=uuid7())
            row = (
                conn.execute(
                    text("""SELECT amount_minor,currency,snapshot FROM commerce.purchase_orders
                WHERE id=:order"""),
                    dict(order=order),
                )
                .mappings()
                .one()
            )
            assert row["amount_minor"] == 110
            assert row["snapshot"]["credit_units"] == 1250
            assert row["snapshot"]["tax_rule_id"] == str(tax.rule_id)
            newer = uuid7()
            conn.execute(
                text("""INSERT INTO commerce.credit_pack_versions
                (id,pack_id,version,credit_units,amount_minor,currency,region)
                SELECT :new,pack_id,2,1500,200,currency,region
                FROM commerce.credit_pack_versions WHERE id=:old"""),
                dict(new=newer, old=version),
            )
            conn.execute(
                text("""UPDATE commerce.credit_pack_versions SET status='PUBLISHED',
                published_at=now(),effective_at=now() WHERE id=:id"""),
                dict(id=newer),
            )
            assert create() == order
            with pytest.raises(LedgerConflict, match="Catalog pack unavailable"):
                create(request_key="stale-catalog-key")

            def begin(request_key="checkout-one", amount=110):
                return prepare_checkout(
                    conn, org, actor, request_key, order, provider, amount, "INR"
                )

            with pytest.raises(LedgerConflict, match="provider unavailable"):
                begin()
            conn.execute(
                text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
                dict(id=provider),
            )
            with pytest.raises(LedgerConflict, match="Checkout amount"):
                begin(amount=100)
            attempt = begin()
            assert begin() == attempt
            with pytest.raises(LedgerConflict, match="already active"):
                begin(request_key="checkout-two")
            ref = str(uuid7())
            with pytest.raises(LedgerConflict, match="evidence mismatch"):
                bind_provider_checkout(conn, org, order, attempt, provider, ref, 100, "INR")
            bind_provider_checkout(conn, org, order, attempt, provider, ref, 110, "INR")
            bind_provider_checkout(conn, org, order, attempt, provider, ref, 110, "INR")
            with pytest.raises(LedgerConflict, match="Conflicting provider checkout"):
                bind_provider_checkout(conn, org, order, attempt, provider, "wrong", 110, "INR")
            assert begin() == attempt
            event = VerifiedCapture(
                provider, str(uuid7()), org, order, attempt, ref, str(uuid7()), 110, "INR"
            )
            result = _deliver(conn, event)
            assert result.disposition == "FULFILLED"
            assert _deliver(conn, event) == result
            with pytest.raises(LedgerConflict, match="not eligible"):
                begin()
            assert conn.execute(
                text("""SELECT granted_units,payment_id FROM commerce.credit_allocations
                WHERE org_id=:org"""),
                dict(org=org),
            ).one() == (1250, result.payment_id)
        finally:
            tx.rollback()


def test_concurrent_catalog_order_and_checkout(database):
    _, engine = database
    with engine.begin() as conn:
        org, actor, provider, version, tax, expires = _catalog(conn)
        conn.execute(
            text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
            dict(id=provider),
        )
    barrier = Barrier(2)

    def create(_):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            return create_catalog_order(
                conn, org, actor, "catalog-race", "CREDIT_PACK", version, tax, expires
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        orders = list(pool.map(create, range(2)))
    assert orders[0] == orders[1]
    barrier = Barrier(2)

    def start(_):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            return prepare_checkout(
                conn, org, actor, "checkout-race", orders[0], provider, 110, "INR"
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(start, range(2)))
    assert attempts[0] == attempts[1]
    with engine.begin() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.purchase_orders WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 1
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM commerce.payment_attempts WHERE org_id=:org"),
                dict(org=org),
            ).scalar_one()
            == 1
        )
        conn.execute(
            text("""UPDATE commerce.purchase_orders SET expires_at=clock_timestamp()
            WHERE id=:order"""),
            dict(order=orders[0]),
        )
        ref = str(uuid7())
        bind_provider_checkout(conn, org, orders[0], attempts[0], provider, ref, 110, "INR")
        assert conn.execute(
            text("SELECT status,provider_ref FROM commerce.payment_attempts WHERE id=:id"),
            dict(id=attempts[0]),
        ).one() == ("EXPIRED", ref)
        event = VerifiedCapture(
            provider, str(uuid7()), org, orders[0], attempts[0], ref, str(uuid7()), 110, "INR"
        )
        assert _deliver(conn, event).disposition == "RECONCILIATION_REQUIRED"


def test_locked_subscription_inclusive_price(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, actor, provider, _, tax, expires = _catalog(conn)
            tier, version, price = uuid7(), uuid7(), uuid7()
            entitlements = {
                "model_version_ids": [],
                "generator_types": ["TEXT_TO_IMAGE"],
                "max_concurrent_jobs": 1,
                "max_paid_outputs": 2,
                "storage_quota_bytes": 10000,
                "media_retention_seconds": 86400,
                "queue_weight": 1,
                "max_resolution_pixels": 1000000,
                "max_video_duration_ms": 1000,
            }
            conn.execute(
                text("""INSERT INTO assets.storage_usage
                (org_id,used_bytes,reserved_bytes,quota_bytes) VALUES (:org,0,0,1000)"""),
                dict(org=org),
            )
            conn.execute(
                text("""INSERT INTO commerce.subscription_plans(id,code,name)
                VALUES (:id,:code,'Synthetic paid')"""),
                dict(id=tier, code=str(tier)),
            )
            conn.execute(
                text("""INSERT INTO commerce.plan_versions
                (id,plan_id,version,display_name,entitlements,allocation_frequency,allocation_units)
                VALUES (:id,:tier,1,'Synthetic paid',CAST(:e AS jsonb),'MONTHLY',1000)"""),
                dict(id=version, tier=tier, e=json.dumps(entitlements)),
            )
            conn.execute(
                text("""INSERT INTO commerce.plan_prices
                (id,plan_version_id,region,currency,billing_interval,amount_minor,tax_inclusive)
                VALUES (:id,:v,'IN','INR','MONTHLY',100,true)"""),
                dict(id=price, v=version),
            )
            conn.execute(
                text("""UPDATE commerce.plan_versions SET status='PUBLISHED',
                published_at=now(),effective_at=now() WHERE id=:id"""),
                dict(id=version),
            )
            with pytest.raises(LedgerConflict, match="Tax assessment"):
                create_catalog_order(
                    conn, org, actor, "subscription-one", "SUBSCRIPTION", price, tax, expires
                )
            inclusive = replace(tax, inclusive=True, net_minor=90)
            order = create_catalog_order(
                conn, org, actor, "subscription-one", "SUBSCRIPTION", price, inclusive, expires
            )
            with pytest.raises(LedgerConflict, match="Conflicting subscription"):
                create_catalog_order(
                    conn, org, actor, "subscription-two", "SUBSCRIPTION", price, inclusive, expires
                )
            conn.execute(
                text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
                dict(id=provider),
            )
            attempt = prepare_checkout(
                conn, org, actor, "subscription-checkout", order, provider, 100, "INR"
            )
            ref = str(uuid7())
            bind_provider_checkout(conn, org, order, attempt, provider, ref, 100, "INR")
            event = VerifiedCapture(
                provider, str(uuid7()), org, order, attempt, ref, str(uuid7()), 100, "INR"
            )
            result = _deliver(conn, event)
            assert result.disposition == "FULFILLED"
            assert conn.execute(
                text("""SELECT plan_version_id,charge_minor FROM commerce.subscription_periods
                WHERE id=:id"""),
                dict(id=order),
            ).one() == (version, 100)
            assert conn.execute(
                text("""SELECT granted_units,payment_id FROM commerce.credit_allocations
                WHERE org_id=:org"""),
                dict(org=org),
            ).one() == (1000, result.payment_id)
        finally:
            tx.rollback()
