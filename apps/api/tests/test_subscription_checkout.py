"""Synthetic owner-authorized renewal and upgrade checkout integration."""

import json
from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid7

import pytest
from sqlalchemy import text
from test_payment_coordinator import _deliver
from test_postgres import database as database
from test_purchase_orders import _catalog

from axora_api.commerce.cycles import anchored_boundary
from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.payment_coordinator import VerifiedCapture
from axora_api.commerce.purchase_orders import (
    bind_provider_checkout,
    create_authorized_upgrade_order,
    create_renewal_order,
    prepare_checkout,
)
from axora_api.commerce.subscription_lifecycle import _latest, quote_change, schedule_cancel

pytestmark = pytest.mark.postgres


def _paid(conn, *, inclusive=False, elapsed=True):
    org, actor, provider, _, tax, expires = _catalog(conn)
    now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    anchor = now - timedelta(days=35 if elapsed else 1)
    boundary = anchored_boundary(anchor, "MONTHLY", 1)
    end = anchored_boundary(anchor, "MONTHLY", 2)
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

    def plan(amount, units):
        tier, version, price = uuid7(), uuid7(), uuid7()
        conn.execute(
            text("""INSERT INTO commerce.subscription_plans(id,code,name)
            VALUES (:id,:code,'Synthetic checkout')"""),
            dict(id=tier, code=str(tier)),
        )
        conn.execute(
            text("""INSERT INTO commerce.plan_versions
            (id,plan_id,version,display_name,entitlements,allocation_frequency,allocation_units)
            VALUES (:id,:tier,1,'Synthetic',CAST(:e AS jsonb),'MONTHLY',:units)"""),
            dict(id=version, tier=tier, e=json.dumps(entitlements), units=units),
        )
        conn.execute(
            text("""INSERT INTO commerce.plan_prices
            (id,plan_version_id,region,currency,billing_interval,amount_minor,tax_inclusive)
            VALUES (:id,:v,'IN','INR','MONTHLY',:amount,:inclusive)"""),
            dict(id=price, v=version, amount=amount, inclusive=inclusive),
        )
        conn.execute(
            text("""UPDATE commerce.plan_versions SET status='PUBLISHED',
            published_at=:at,effective_at=:at WHERE id=:id"""),
            dict(id=version, at=anchor),
        )
        return version, price

    version, price = plan(100, 1000)
    high, high_price = plan(200, 2000)
    sub, period = uuid7(), uuid7()
    billing = conn.execute(
        text("SELECT id FROM commerce.billing_accounts WHERE org_id=:org"), dict(org=org)
    ).scalar_one()
    conn.execute(
        text("""INSERT INTO assets.storage_usage (org_id,used_bytes,reserved_bytes,quota_bytes)
        VALUES (:org,0,0,10000)"""),
        dict(org=org),
    )
    conn.execute(
        text("""INSERT INTO commerce.subscriptions
        (id,org_id,billing_account_id,status,auto_renew,billing_anchor)
        VALUES (:id,:org,:billing,'ACTIVE',false,:anchor)"""),
        dict(id=sub, org=org, billing=billing, anchor=anchor),
    )
    conn.execute(
        text("""INSERT INTO commerce.subscription_periods
        (id,org_id,subscription_id,plan_version_id,price_id,starts_at,ends_at,
         billing_interval,charge_minor,currency,entitlement_snapshot)
        VALUES (:id,:org,:sub,:v,:p,:start,:end,'MONTHLY',100,'INR',CAST(:e AS jsonb))"""),
        dict(
            id=period,
            org=org,
            sub=sub,
            v=version,
            p=price,
            start=anchor,
            end=boundary,
            e=json.dumps(entitlements),
        ),
    )
    conn.execute(
        text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
        dict(id=provider),
    )
    return org, actor, provider, tax, expires, period, price, high, high_price, boundary, end


def _start(conn, org, actor, provider, order, total):
    return prepare_checkout(conn, org, actor, str(order), order, provider, total, "INR")


def _capture(conn, org, provider, order, attempt, total):
    ref = str(uuid7())
    bind_provider_checkout(conn, org, order, attempt, provider, ref, total, "INR")
    event = VerifiedCapture(
        provider, str(uuid7()), org, order, attempt, ref, str(uuid7()), total, "INR"
    )
    result = _deliver(conn, event)
    assert _deliver(conn, event) == result
    return result


def test_owner_renewal_and_upgrade_checkout(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, actor, provider, tax, expires, period, price, high, hp, boundary, end = _paid(conn)

            def renew(user=actor, assessment=tax, key="renewal-order"):
                return create_renewal_order(
                    conn, org, user, key, period, price, assessment, expires
                )

            with pytest.raises(LedgerConflict, match="Active owner"):
                renew(user=uuid7())
            with pytest.raises(LedgerConflict, match="Tax assessment"):
                renew(assessment=replace(tax, net_minor=99))
            order = renew()
            assert renew() == order
            with pytest.raises(LedgerConflict, match="Conflicting pending renewal"):
                renew(key="renewal-another")
            with pytest.raises(LedgerConflict, match="Checkout amount"):
                _start(conn, org, actor, provider, order, 100)
            attempt = _start(conn, org, actor, provider, order, 110)
            assert _start(conn, org, actor, provider, order, 110) == attempt
            payment = _capture(conn, org, provider, order, attempt, 110)
            assert payment.disposition == "FULFILLED"
            assert conn.execute(
                text("""SELECT starts_at,ends_at,charge_minor FROM commerce.subscription_periods
                WHERE id=:id"""),
                dict(id=order),
            ).one() == (boundary, end, 110)
            assert (
                conn.execute(
                    text("SELECT ends_at FROM commerce.subscription_periods WHERE id=:id"),
                    dict(id=period),
                ).scalar_one()
                == boundary
            )
            quote = quote_change(conn, org, high, hp, "UPGRADE")
            qid = UUID(quote["id"])
            assessed = replace(tax, net_minor=quote["amount_minor"])
            with pytest.raises(LedgerConflict, match="Active owner"):
                create_authorized_upgrade_order(conn, org, uuid7(), "upgrade-order", qid, assessed)
            with pytest.raises(LedgerConflict, match="Tax assessment"):
                create_authorized_upgrade_order(
                    conn, org, actor, "upgrade-order", qid, replace(assessed, net_minor=1)
                )
            upgrade = create_authorized_upgrade_order(
                conn, org, actor, "upgrade-order", qid, assessed
            )
            assert (
                create_authorized_upgrade_order(conn, org, actor, "upgrade-order", qid, assessed)
                == upgrade
            )
            total = assessed.net_minor + assessed.tax_minor
            attempt = _start(conn, org, actor, provider, upgrade, total)
            # Cancellation after local reservation must retain late provider reference without
            # activating the payment. Roll back this scenario to test the successful path too.
            with conn.begin_nested() as sp:
                schedule_cancel(conn, org)
                assert (
                    _capture(conn, org, provider, upgrade, attempt, total).disposition
                    == "RECONCILIATION_REQUIRED"
                )
                assert _latest(conn, org)["plan_version_id"] != high
                sp.rollback()
            assert _capture(conn, org, provider, upgrade, attempt, total).disposition == "FULFILLED"
            current = _latest(conn, org)
            assert current["plan_version_id"] == high
            assert current["period_id"] == order
            assert not current["auto_renew"]
            assert (
                conn.execute(
                    text("""SELECT sum(granted_units) FROM commerce.credit_allocations
                WHERE org_id=:org"""),
                    dict(org=org),
                ).scalar_one()
                == 1000 + quote["extra_credit_units"]
            )
        finally:
            tx.rollback()


def test_renewal_cancellation_and_early_checkout(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, actor, provider, tax, expires, period, price, *_ = _paid(conn, elapsed=False)
            with pytest.raises(LedgerConflict, match="elapsed paid period"):
                create_renewal_order(conn, org, actor, "early-renewal", period, price, tax, expires)
            org, actor, provider, tax, expires, period, price, *_ = _paid(conn)
            order = create_renewal_order(
                conn, org, actor, "renewal-cancel", period, price, tax, expires
            )
            attempt = _start(conn, org, actor, provider, order, 110)
            schedule_cancel(conn, org)
            with pytest.raises(LedgerConflict, match="cancelled or ambiguous"):
                _start(conn, org, actor, provider, order, 110)
            assert (
                _capture(conn, org, provider, order, attempt, 110).disposition
                == "RECONCILIATION_REQUIRED"
            )
            assert _latest(conn, org)["period_id"] == period
            assert (
                conn.execute(
                    text("SELECT count(*) FROM commerce.credit_allocations WHERE org_id=:org"),
                    dict(org=org),
                ).scalar_one()
                == 0
            )
        finally:
            tx.rollback()


def test_inclusive_renewal_and_gated_upgrade(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            org, actor, provider, tax, expires, period, price, high, hp, *_ = _paid(
                conn, inclusive=True
            )
            with pytest.raises(LedgerConflict, match="Tax assessment"):
                create_renewal_order(
                    conn, org, actor, "inclusive-renew", period, price, tax, expires
                )
            inclusive = replace(tax, inclusive=True, net_minor=90)
            order = create_renewal_order(
                conn, org, actor, "inclusive-renew", period, price, inclusive, expires
            )
            attempt = _start(conn, org, actor, provider, order, 100)
            assert _capture(conn, org, provider, order, attempt, 100).disposition == "FULFILLED"
            quote = quote_change(conn, org, high, hp, "UPGRADE")
            with pytest.raises(LedgerConflict, match="Inclusive upgrade tax conversion"):
                create_authorized_upgrade_order(
                    conn, org, actor, "inclusive-upgrade", UUID(quote["id"]), inclusive
                )
        finally:
            tx.rollback()
