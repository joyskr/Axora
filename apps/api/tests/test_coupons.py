"""Internal coupon pricing, concurrency, payment binding and safe release."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from uuid import uuid7

import pytest
from sqlalchemy import text
from test_postgres import database as database
from test_purchase_orders import _catalog
from test_subscription_checkout import _capture, _start

from axora_api.commerce.coupons import release_expired_coupon
from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.purchase_orders import create_catalog_order

pytestmark = pytest.mark.postgres


def _campaign(conn, max_total=1, max_user=1):
    campaign = uuid7()
    now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    rules = {
        "coupon": {
            "currency": "INR",
            "eligible_kinds": ["CREDIT_PACK"],
            "minimum_minor": 100,
            "basis_points": 1000,
            "max_total": max_total,
            "max_per_user": max_user,
        }
    }
    conn.execute(
        text("""
            INSERT INTO commerce.promotional_campaigns
            (id,version,code,enabled,rules,budget_units,starts_at,ends_at)
            VALUES (:id,1,:code,true,CAST(:rules AS jsonb),NULL,:now,:end)
        """),
        dict(
            id=campaign,
            code=str(campaign),
            rules=json.dumps(rules),
            now=now,
            end=now + timedelta(days=1),
        ),
    )
    conn.execute(
        text("""
            UPDATE commerce.promotional_campaigns SET status='PUBLISHED',
            effective_at=:now,published_at=:now WHERE id=:id
        """),
        dict(now=now, id=campaign),
    )
    return campaign


def _account(conn):
    org, actor, provider, pack, tax, expires = _catalog(conn)
    conn.execute(
        text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"),
        dict(id=actor),
    )
    conn.execute(
        text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
        dict(id=provider),
    )
    return org, actor, provider, pack, replace(tax, net_minor=90, tax_minor=9), expires


def _create(conn, account, campaign, key):
    org, actor, _, pack, tax, expires = account
    return create_catalog_order(
        conn, org, actor, key, "CREDIT_PACK", pack, tax, expires, coupon_campaign=campaign
    )


def test_coupon_atomic_discount_tax_capture_and_replay(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            account = _account(conn)
            org, actor, provider, pack, tax, expires = account
            campaign = _campaign(conn)
            with pytest.raises(LedgerConflict, match="Tax assessment"):
                create_catalog_order(
                    conn,
                    org,
                    actor,
                    "invalid-tax",
                    "CREDIT_PACK",
                    pack,
                    replace(tax, net_minor=100),
                    expires,
                    coupon_campaign=campaign,
                )
            order = _create(conn, account, campaign, "coupon-order")
            assert _create(conn, account, campaign, "coupon-order") == order
            with pytest.raises(LedgerConflict, match="idempotency"):
                _create(conn, account, uuid7(), "coupon-order")
            with pytest.raises(LedgerConflict, match="usage limit"):
                _create(conn, account, campaign, "coupon-second")
            assert conn.execute(
                text("""
                    SELECT catalog_minor,discount_minor,payable_minor,status
                    FROM commerce.coupon_redemptions WHERE order_id=:id
                """),
                dict(id=order),
            ).one() == (100, 10, 99, "RESERVED")
            with pytest.raises(LedgerConflict, match="safely expired"):
                release_expired_coupon(conn, org, order)
            with pytest.raises(LedgerConflict, match="Checkout amount"):
                _start(conn, org, actor, provider, order, 110)
            attempt = _start(conn, org, actor, provider, order, 99)
            result = _capture(conn, org, provider, order, attempt, 99)
            assert result.disposition == "FULFILLED"
            assert conn.execute(
                text("""
                    SELECT status,payment_id FROM commerce.coupon_redemptions WHERE order_id=:id
                """),
                dict(id=order),
            ).one() == ("REDEEMED", result.payment_id)
            assert (
                conn.execute(
                    text(
                        "SELECT granted_units FROM commerce.credit_allocations WHERE payment_id=:id"
                    ),
                    dict(id=result.payment_id),
                ).scalar_one()
                == 1250
            )
            with pytest.raises(LedgerConflict, match="usage limit"):
                _create(conn, account, campaign, "coupon-third")
        finally:
            tx.rollback()


def test_coupon_concurrent_limit_and_unattempted_expiry(database):
    _, engine = database
    with engine.begin() as conn:
        campaign = _campaign(conn)
        accounts = [_account(conn), _account(conn)]
    barrier = Barrier(2)

    def reserve(account):
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            try:
                order = _create(conn, account, campaign, "coupon-race")
            except LedgerConflict as exc:
                assert "usage limit" in str(exc)
                order = None
            return account, order

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(reserve, accounts))
    winners = [(account, order) for account, order in outcomes if order is not None]
    assert len(winners) == 1
    winner, order = winners[0]
    loser = next(account for account, result in outcomes if result is None)
    org = winner[0]
    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE commerce.purchase_orders SET expires_at=clock_timestamp()-interval '1 sec'
                WHERE id=:id
            """),
            dict(id=order),
        )
        assert release_expired_coupon(conn, org, order)
        assert release_expired_coupon(conn, org, order)
        next_order = _create(conn, loser, campaign, "coupon-retry")
        loser_org, actor, provider, *_ = loser
        _start(conn, loser_org, actor, provider, next_order, 99)
        conn.execute(
            text("""
                UPDATE commerce.purchase_orders SET expires_at=clock_timestamp()-interval '1 sec'
                WHERE id=:id
            """),
            dict(id=next_order),
        )
        with pytest.raises(LedgerConflict, match="Attempted payment"):
            release_expired_coupon(conn, loser_org, next_order)
        assert (
            conn.execute(
                text("SELECT status FROM commerce.coupon_redemptions WHERE order_id=:id"),
                dict(id=next_order),
            ).scalar_one()
            == "RESERVED"
        )
