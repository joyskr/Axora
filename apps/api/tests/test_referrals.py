"""Synthetic verified capture referral reward tests."""

import json
from datetime import timedelta
from uuid import uuid7

import pytest
from sqlalchemy import text
from test_postgres import database as database
from test_purchase_orders import _catalog
from test_subscription_checkout import _capture, _start

from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.purchase_orders import create_catalog_order
from axora_api.commerce.referrals import accept_referral, reward_referral

pytestmark = pytest.mark.postgres


def test_referral_first_payment_and_atomic_promotional_reward(database):
    _, engine = database
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            referrer_org, referrer, *_ = _catalog(conn)
            referred_org, referred, provider, pack, tax, expires = _catalog(conn)
            for user in (referrer, referred):
                conn.execute(
                    text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"),
                    dict(id=user),
                )
            campaign = uuid7()
            now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
            rules = {
                "referral": {
                    "currency": "INR",
                    "minimum_minor": 100,
                    "referrer_units": 30,
                    "referred_units": 40,
                    "validity_seconds": 86400,
                    "eligible_kinds": ["CREDIT_PACK"],
                }
            }
            conn.execute(
                text("""
                    INSERT INTO commerce.promotional_campaigns
                    (id,version,code,enabled,rules,budget_units,starts_at,ends_at)
                    VALUES (:id,1,:code,true,CAST(:rules AS jsonb),100,:now,:end)
                """),
                dict(
                    id=campaign,
                    code=str(campaign),
                    rules=json.dumps(rules),
                    now=now,
                    end=now + timedelta(days=2),
                ),
            )
            conn.execute(
                text("""
                    UPDATE commerce.promotional_campaigns SET status='PUBLISHED',
                    effective_at=:now,published_at=:now WHERE id=:id
                """),
                dict(now=now, id=campaign),
            )
            with pytest.raises(LedgerConflict, match="Self-referral"):
                accept_referral(conn, campaign, referred_org, referred, referred_org, referred)
            attribution = accept_referral(
                conn, campaign, referrer_org, referrer, referred_org, referred
            )
            assert (
                accept_referral(conn, campaign, referrer_org, referrer, referred_org, referred)
                == attribution
            )
            with pytest.raises(LedgerConflict, match="First qualifying"):
                reward_referral(conn, referred_org, attribution, uuid7())
            order = create_catalog_order(
                conn, referred_org, referred, "referral-order", "CREDIT_PACK", pack, tax, expires
            )
            conn.execute(
                text("UPDATE commerce.payment_providers SET enabled=true WHERE id=:id"),
                dict(id=provider),
            )
            attempt = _start(conn, referred_org, referred, provider, order, 110)
            captured = _capture(conn, referred_org, provider, order, attempt, 110)
            assert captured.disposition == "FULFILLED"
            grants = reward_referral(conn, referred_org, attribution, captured.payment_id)
            assert reward_referral(conn, referred_org, attribution, captured.payment_id) == grants
            with pytest.raises(LedgerConflict, match="already rewarded"):
                reward_referral(conn, referred_org, attribution, uuid7())
            rows = conn.execute(
                text("""
                    SELECT org_id,granted_units,funding_class FROM commerce.credit_allocations
                    WHERE promo_grant_id IN (:first,:second)
                """),
                dict(first=grants[0], second=grants[1]),
            ).all()
            assert set(rows) == {
                (referrer_org, 30, "PROMOTIONAL"),
                (referred_org, 40, "PROMOTIONAL"),
            }
        finally:
            tx.rollback()
