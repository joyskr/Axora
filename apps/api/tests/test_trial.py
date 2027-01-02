"""Internal D-105 trial admission, concurrency and accounting checks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid7

import pytest
from sqlalchemy import text
from test_postgres import _insert_project_owner
from test_postgres import database as database

from axora_api.commerce.ledger import LedgerConflict
from axora_api.commerce.trial import activate_trial, advance_trial, reserve_trial

pytestmark = pytest.mark.postgres


def _owner(conn):
    user, org = _insert_project_owner(conn)
    conn.execute(
        text("INSERT INTO commerce.credit_wallets(id,org_id) VALUES (:id,:org)"),
        dict(id=uuid7(), org=org),
    )
    return user, org


def _setup_trial(conn):
    model, version = uuid7(), uuid7()
    conn.execute(
        text("INSERT INTO catalog.ai_models(id,code,name,enabled) VALUES (:m,:c,'Trial',true)"),
        dict(m=model, c=str(model)),
    )
    conn.execute(
        text("""
            INSERT INTO catalog.model_versions
            (id,model_id,version,config_version,display_name,capabilities,parameter_schema,enabled)
            VALUES (:v,:m,'fixture',1,'Trial','{}','{}',true)
        """),
        dict(v=version, m=model),
    )
    conn.execute(
        text("""
            UPDATE catalog.model_versions SET status='PUBLISHED',
            effective_at=now(),published_at=now() WHERE id=:id
        """),
        dict(id=version),
    )
    conn.execute(
        text("""
            INSERT INTO commerce.trial_months
            (month_start,currency,model_version_id,cost_minor,limit_minor,enabled)
            VALUES (date_trunc('month',now() AT TIME ZONE 'UTC')::date,'INR',:v,10,10,true)
        """),
        dict(v=version),
    )
    return version


def test_trial_concurrent_budget_and_verified_cost(database):
    _, engine = database
    with engine.begin() as conn:
        model = _setup_trial(conn)
        accounts = [_owner(conn), _owner(conn)]
        for user, org in accounts:
            with pytest.raises(LedgerConflict, match="Verified personal"):
                activate_trial(conn, org, user)
            conn.execute(
                text("UPDATE iam.users SET email_verified_at=now() WHERE id=:id"),
                dict(id=user),
            )
            assert activate_trial(conn, org, user) == user
            assert activate_trial(conn, org, user) == user
            with pytest.raises(LedgerConflict, match="Single text-to-image"):
                reserve_trial(conn, org, user, "trial-video", model, "TEXT_TO_VIDEO", 1)
            with pytest.raises(LedgerConflict, match="Trial ineligible"):
                reserve_trial(conn, org, user, "trial-bulk", model, "TEXT_TO_IMAGE", 2)

    barrier = Barrier(2)

    def attempt(account):
        user, org = account
        with engine.begin() as conn:
            barrier.wait(timeout=10)
            try:
                result = reserve_trial(conn, org, user, "trial-first", model, "TEXT_TO_IMAGE", 1)
            except LedgerConflict:
                result = None
            return account, result

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, accounts))
    successes = [(account, result) for account, result in outcomes if result is not None]
    assert len(successes) == 1
    (user, org), reservation = successes[0]
    with engine.begin() as conn:
        assert (
            reserve_trial(conn, org, user, "trial-first", model, "TEXT_TO_IMAGE", 1) == reservation
        )
        assert advance_trial(conn, org, user, reservation, "RELEASE") == "RELEASED"
        reservation = reserve_trial(conn, org, user, "trial-second", model, "TEXT_TO_IMAGE", 1)
        assert advance_trial(conn, org, user, reservation, "SUBMIT") == "SUBMITTED"
        with pytest.raises(LedgerConflict, match="Invalid trial transition"):
            advance_trial(conn, org, user, reservation, "RELEASE")
        evidence = str(uuid7())
        assert (
            advance_trial(
                conn, org, user, reservation, "SETTLE", actual_minor=11, evidence_ref=evidence
            )
            == "SETTLED"
        )
        assert (
            advance_trial(
                conn, org, user, reservation, "SETTLE", actual_minor=11, evidence_ref=evidence
            )
            == "SETTLED"
        )
        with pytest.raises(LedgerConflict, match="Conflicting trial settlement"):
            advance_trial(
                conn, org, user, reservation, "SETTLE", actual_minor=10, evidence_ref=evidence
            )
        assert conn.execute(
            text("SELECT committed_minor,spent_minor FROM commerce.trial_months")
        ).one() == (0, 11)
        for account_user, account_org in accounts:
            with pytest.raises(LedgerConflict, match="Trial ineligible"):
                reserve_trial(
                    conn, account_org, account_user, "trial-third", model, "TEXT_TO_IMAGE", 1
                )
        # Fixture rows intentionally remain only in the disposable test database.
