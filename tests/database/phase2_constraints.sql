-- Disposable empty PostgreSQL database only. Apply docs/database/schema.sql first.
-- Test the actual target DDL (not the future application service invariants).
BEGIN;
CREATE FUNCTION pg_temp.expect_rejection(stmt text, expected_state text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  BEGIN
    EXECUTE stmt;
  EXCEPTION WHEN OTHERS THEN
    IF SQLSTATE = expected_state THEN RETURN; END IF;
    RAISE EXCEPTION 'Wrong SQLSTATE: expected %, got % for %', expected_state, SQLSTATE, stmt;
  END;
  RAISE EXCEPTION 'Statement unexpectedly accepted: %', stmt;
END;
$$;
DO $$
DECLARE
  ua uuid := '018f0000-0000-7000-8000-000000000001';
  ub uuid := '018f0000-0000-7000-8000-000000000002';
  oa uuid := '018f0000-0000-7000-8000-000000000003';
  ob uuid := '018f0000-0000-7000-8000-000000000004';
  w uuid := '018f0000-0000-7000-8000-000000000005';
  a uuid := '018f0000-0000-7000-8000-000000000006';
  e uuid := '018f0000-0000-7000-8000-000000000007';
  p uuid := '018f0000-0000-7000-8000-000000000008';
  m uuid := '018f0000-0000-7000-8000-000000000009';
  model uuid := '018f0000-0000-7000-8000-000000000010';
  mv uuid := '018f0000-0000-7000-8000-000000000011';
  wf uuid := '018f0000-0000-7000-8000-000000000012';
  pr uuid := '018f0000-0000-7000-8000-000000000013';
  pv uuid := '018f0000-0000-7000-8000-000000000014';
  q uuid := '018f0000-0000-7000-8000-000000000015';
  j uuid := '018f0000-0000-7000-8000-000000000016';
  att uuid := '018f0000-0000-7000-8000-000000000017';
  d uuid := '018f0000-0000-7000-8000-000000000018';
  op uuid := '018f0000-0000-7000-8000-000000000019';
  extra uuid := '018f0000-0000-7000-8000-000000000020';
  n integer;
BEGIN
  SELECT count(*) INTO n FROM information_schema.tables
   WHERE table_schema IN ('iam','commerce','catalog','assets','jobs','compute','ops')
     AND table_type='BASE TABLE';
  IF n <> 104 THEN RAISE EXCEPTION 'Expected 104 tables, got %', n; END IF;
  INSERT INTO iam.users(id,email_normalized,status) VALUES
    (ua,'a@example.invalid','ACTIVE'),(ub,'b@example.invalid','ACTIVE');
  INSERT INTO iam.organizations(id,owner_user_id,kind,name,status)
    VALUES(oa,ua,'PERSONAL','A','ACTIVE'),(ob,ub,'PERSONAL','B','ACTIVE');
  INSERT INTO iam.organization_members(org_id,user_id,role)
    VALUES(oa,ua,'OWNER'),(ob,ub,'OWNER');
  PERFORM pg_temp.expect_rejection(format(
    'INSERT INTO iam.organizations(id,owner_user_id,kind,name,status) VALUES(%L,%L,''PERSONAL'',''duplicate'',''ACTIVE'')', extra,ua), '23505');
  INSERT INTO commerce.credit_wallets(id,org_id) VALUES(w,oa);
  INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,source_key)
    VALUES(a,oa,w,'PURCHASED','PAID','PURCHASED',1000,now(),'synthetic-purchase');
  INSERT INTO commerce.credit_balances VALUES(oa,a,1000,0,0,0,0,0);
  PERFORM pg_temp.expect_rejection(format('UPDATE commerce.credit_balances SET available_units=-1 WHERE allocation_id=%L',a),'23514');
  PERFORM pg_temp.expect_rejection(format(
    'INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,source_key) VALUES(%L,%L,%L,''FREE'',''PAID'',''FREE'',1000,now(),''bad-funding'')',extra,oa,w),'23514');
  PERFORM pg_temp.expect_rejection(format('UPDATE commerce.credit_allocations SET expires_at=issued_at+interval ''1 day'' WHERE id=%L',a),'P0001');
  PERFORM pg_temp.expect_rejection(format('INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,expires_at,source_key) VALUES(%L,%L,%L,''PURCHASED'',''PAID'',''PURCHASED'',1000,now(),now()+interval ''1 day'',''bad-expiry'')',extra,oa,w),'23514');
  INSERT INTO commerce.credit_ledger_entries(id,org_id,allocation_id,operation_id,movement_no,kind,from_bucket,to_bucket,units,reason,occurred_at)
    VALUES(e,oa,a,op,0,'PURCHASE','SOURCE','AVAILABLE',1000,'synthetic test',now());
  PERFORM pg_temp.expect_rejection(format('UPDATE commerce.credit_ledger_entries SET units=2000 WHERE id=%L',e),'P0001');
  PERFORM pg_temp.expect_rejection(format('DELETE FROM commerce.credit_ledger_entries WHERE id=%L',e),'P0001');
  PERFORM pg_temp.expect_rejection(format(
    'INSERT INTO commerce.credit_ledger_entries(id,org_id,allocation_id,operation_id,movement_no,kind,from_bucket,to_bucket,units,reason,occurred_at) VALUES(%L,%L,%L,%L,0,''PURCHASE'',''SOURCE'',''AVAILABLE'',1000,''duplicate'',now())',extra,oa,a,op),'23505');
  INSERT INTO assets.projects(id,org_id,name,created_by) VALUES(p,oa,'Synthetic project',ua);
  INSERT INTO assets.media_assets(id,org_id,kind,origin,status) VALUES(m,ob,'IMAGE','UPLOAD','ACTIVE');
  PERFORM pg_temp.expect_rejection(format('INSERT INTO assets.project_assets VALUES(%L,%L,%L)',oa,p,m),'23503');
  INSERT INTO catalog.ai_models(id,code,name) VALUES(model,'mock','Mock test');
  INSERT INTO catalog.model_versions(id,model_id,version,config_version,display_name,capabilities,parameter_schema) VALUES(mv,model,'1',1,'Mock','{}','{}');
  INSERT INTO catalog.model_workflows(id,model_version_id,version,adapter,workflow_ref,sha256) VALUES(wf,mv,1,'mock','mock',repeat('0',64));
  INSERT INTO catalog.pricing_rules VALUES(pr,mv,'mock');
  INSERT INTO catalog.pricing_rule_versions(id,rule_id,version,rules) VALUES(pv,pr,1,'{}');
  UPDATE catalog.model_versions SET status='PUBLISHED',effective_at=now(),published_at=now() WHERE id=mv;
  UPDATE catalog.pricing_rule_versions SET status='PUBLISHED',effective_at=now(),published_at=now() WHERE id=pv;
  INSERT INTO jobs.generation_quotes(id,org_id,requester_id,model_version_id,workflow_id,pricing_version_id,funding_class,generation_type,output_count,max_units,spec,entitlement_snapshot,retention_snapshot,estimated_storage_bytes,expires_at,created_at)
    VALUES(q,oa,ua,mv,wf,pv,'PAID','TEXT_TO_IMAGE',2,1000,'{}','{}','{}',100,now()+interval '5 minutes',now());
  PERFORM pg_temp.expect_rejection(format('UPDATE jobs.generation_quotes SET funding_class=''PROMOTIONAL'' WHERE id=%L',q),'23514');
  INSERT INTO jobs.generation_jobs(id,org_id,quote_id,requester_id,status,deadline,accepted_at)
    VALUES(j,oa,q,ua,'QUEUED',now()+interval '1 hour',now());
  PERFORM pg_temp.expect_rejection(format(
    'INSERT INTO jobs.generation_jobs(id,org_id,quote_id,requester_id,status,deadline,accepted_at) VALUES(%L,%L,%L,%L,''QUEUED'',now()+interval ''1 hour'',now())',extra,oa,q,ua),'23505');
  INSERT INTO jobs.generation_attempts(id,org_id,job_id,attempt_no,status) VALUES(att,oa,j,1,'ASSIGNED');
  PERFORM pg_temp.expect_rejection(format(
    'INSERT INTO jobs.generation_attempts(id,org_id,job_id,attempt_no,status) VALUES(%L,%L,%L,2,''RUNNING'')',extra,oa,j),'23505');
  UPDATE jobs.generation_attempts SET status='FAILED' WHERE id=att;
  INSERT INTO jobs.generation_attempts(id,org_id,job_id,attempt_no,status) VALUES(extra,oa,j,2,'ASSIGNED');
  INSERT INTO ops.deletion_requests(id,org_id,user_id,status,verified_at,deactivated_at,recovery_deadline)
    VALUES(d,oa,ua,'DEACTIVATED',now(),now(),now()+interval '720 hours');
  PERFORM pg_temp.expect_rejection(format('UPDATE ops.deletion_requests SET recovery_deadline=deactivated_at WHERE id=%L',d),'23514');
  RAISE NOTICE 'PASS: table inventory, organization uniqueness, nonnegative credit balances, funding class, purchased expiry, ledger immutability/idempotency, tenant FK, promotional batch restriction, quote one-use, one active attempt and 30-day recovery interval';
END;
$$;
CREATE FUNCTION pg_temp.fixture(n integer) RETURNS uuid LANGUAGE sql IMMUTABLE AS $$
 SELECT ('018f0000-0000-7000-8000-'||lpad(n::text,12,'0'))::uuid;
$$;
DO $$
DECLARE
 ua uuid:=pg_temp.fixture(1); ub uuid:=pg_temp.fixture(2);
 oa uuid:=pg_temp.fixture(3); ob uuid:=pg_temp.fixture(4);
 w uuid:=pg_temp.fixture(5); a uuid:=pg_temp.fixture(6);
 mv uuid:=pg_temp.fixture(11); wf uuid:=pg_temp.fixture(12);
 q uuid:=pg_temp.fixture(15); j uuid:=pg_temp.fixture(16);
 att uuid:=pg_temp.fixture(17); d uuid:=pg_temp.fixture(18); retry uuid:=pg_temp.fixture(20);
 ba uuid:=pg_temp.fixture(101); ord1 uuid:=pg_temp.fixture(102); ord2 uuid:=pg_temp.fixture(103);
 provider uuid:=pg_temp.fixture(104); other_provider uuid:=pg_temp.fixture(105);
 pay_attempt uuid:=pg_temp.fixture(106); pay uuid:=pg_temp.fixture(107); wrong_pay uuid:=pg_temp.fixture(108);
 other uuid:=pg_temp.fixture(109); free_lot uuid:=pg_temp.fixture(110); comp uuid:=pg_temp.fixture(111);
 fam uuid:=pg_temp.fixture(112); ses uuid:=pg_temp.fixture(113); ses2 uuid:=pg_temp.fixture(114);
 out0 uuid:=pg_temp.fixture(115); out1 uuid:=pg_temp.fixture(116); asset uuid:=pg_temp.fixture(117);
 upl uuid:=pg_temp.fixture(118); plan uuid:=pg_temp.fixture(119); version1 uuid:=pg_temp.fixture(120);
 price uuid:=pg_temp.fixture(121); gp uuid:=pg_temp.fixture(122); gpv uuid:=pg_temp.fixture(123);
 budget uuid:=pg_temp.fixture(124); budget2 uuid:=pg_temp.fixture(125); win uuid:=pg_temp.fixture(126); spr uuid:=pg_temp.fixture(127);
BEGIN
 -- Auth/session-family and verified deletion.
 INSERT INTO iam.sessions(id,user_id,family_id,refresh_token_hash,csrf_token_hash,family_expires_at,expires_at)
 VALUES(ses,ua,fam,'synthetic-refresh-1','synthetic-csrf-1',now()+interval '30 days',now()+interval '30 days');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO iam.sessions(id,user_id,family_id,refresh_token_hash,csrf_token_hash,family_expires_at,expires_at) VALUES(%L,%L,%L,''synthetic-refresh-2'',''synthetic-csrf-2'',now()+interval ''30 days'',now()+interval ''30 days'')',ses2,ua,fam),'23505');
 UPDATE iam.sessions SET rotated_at=now() WHERE id=ses;
 INSERT INTO iam.sessions(id,user_id,family_id,refresh_token_hash,csrf_token_hash,family_expires_at,expires_at)
 VALUES(ses2,ua,fam,'synthetic-refresh-2','synthetic-csrf-2',now()+interval '30 days',now()+interval '30 days');
 PERFORM pg_temp.expect_rejection(format('UPDATE iam.sessions SET expires_at=family_expires_at+interval ''1 second'' WHERE id=%L',ses2),'23514');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO ops.deletion_requests(id,org_id,user_id,status) VALUES(%L,%L,%L,''DEACTIVATED'')',other,ob,ub),'23514');
 PERFORM pg_temp.expect_rejection(format('UPDATE ops.deletion_requests SET status=''RECOVERED'',recovered_at=recovery_deadline WHERE id=%L',d),'23514');
 PERFORM pg_temp.expect_rejection(format('UPDATE ops.deletion_requests SET status=''IRREVERSIBLE_CLEANUP'',cleanup_started_at=deactivated_at WHERE id=%L',d),'23514');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO assets.projects(id,org_id,name,created_by) VALUES(%L,%L,''Cross tenant'',%L)',other,oa,ub),'23503');
 -- Credit provenance: same original class, no compensation conversion, finite promotional expiry.
 INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,expires_at,source_key)
 VALUES(free_lot,oa,w,'FREE','PROMOTIONAL','FREE',500,now()-interval '2 days',now()-interval '1 day','synthetic-free');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,source_key) VALUES(%L,%L,%L,''FREE'',''PAID'',''PURCHASED'',500,now(),''bad-kind'')',other,oa,w),'23514');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,source_allocation_id,source_key) VALUES(%L,%L,%L,''COMPENSATION'',''PAID'',''PURCHASED'',500,now(),%L,''bad-conversion'')',other,oa,w,free_lot),'23503');
 INSERT INTO commerce.credit_allocations(id,org_id,wallet_id,kind,funding_class,original_kind,granted_units,issued_at,expires_at,source_allocation_id,source_key)
 VALUES(comp,oa,w,'COMPENSATION','PROMOTIONAL','FREE',500,now(),now()+interval '168 hours',free_lot,'synthetic-restoration');
 -- Verified payment matches exact order + provider. Mismatched amount can be recorded, never fulfilled.
 INSERT INTO commerce.billing_accounts(id,org_id,region,currency) VALUES(ba,oa,'IN','INR');
 INSERT INTO commerce.purchase_orders(id,org_id,billing_account_id,kind,status,amount_minor,currency,snapshot,expires_at)
 VALUES(ord1,oa,ba,'CREDIT_PACK','PENDING',100,'INR','{}',now()+interval '1 hour'),
       (ord2,oa,ba,'CREDIT_PACK','PENDING',100,'INR','{}',now()+interval '1 hour');
 INSERT INTO commerce.payment_providers(id,code,enabled) VALUES(provider,'synthetic',true),(other_provider,'other-synthetic',true);
 INSERT INTO commerce.payment_attempts(id,org_id,order_id,provider_id,status) VALUES(pay_attempt,oa,ord1,provider,'SUCCEEDED');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO commerce.payment_transactions(id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,amount_minor,currency,verified_at) VALUES(%L,%L,%L,%L,%L,''wrong-provider'',100,''INR'',now())',other,oa,ord1,pay_attempt,other_provider),'23503');
 INSERT INTO commerce.payment_transactions(id,org_id,order_id,attempt_id,provider_id,provider_transaction_ref,amount_minor,currency,verified_at)
 VALUES(pay,oa,ord1,pay_attempt,provider,'synthetic-paid',100,'INR',now()),(wrong_pay,oa,ord1,pay_attempt,provider,'synthetic-mismatch',90,'INR',now());
 PERFORM pg_temp.expect_rejection(format('INSERT INTO commerce.order_fulfillments(org_id,order_id,payment_id,fulfilled_at,amount_minor,currency) VALUES(%L,%L,%L,now(),100,''INR'')',oa,ord2,pay),'23503');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO commerce.order_fulfillments(org_id,order_id,payment_id,fulfilled_at,amount_minor,currency) VALUES(%L,%L,%L,now(),90,''INR'')',oa,ord1,wrong_pay),'23503');
 INSERT INTO commerce.order_fulfillments(org_id,order_id,payment_id,fulfilled_at,amount_minor,currency) VALUES(oa,ord1,pay,now(),100,'INR');
 PERFORM pg_temp.expect_rejection(format('UPDATE commerce.payment_transactions SET amount_minor=101 WHERE id=%L',pay),'P0001');
 -- Attempt-specific durable outputs and scoped upload association.
 INSERT INTO jobs.job_outputs(id,org_id,job_id,output_no,status) VALUES(out0,oa,j,0,'PENDING'),(out1,oa,j,1,'PENDING');
 INSERT INTO jobs.attempt_outputs(org_id,job_id,attempt_id,output_no) VALUES(oa,j,att,0),(oa,j,att,1);
 PERFORM pg_temp.expect_rejection(format('INSERT INTO jobs.attempt_outputs(org_id,job_id,attempt_id,output_no) VALUES(%L,%L,%L,2)',oa,j,att),'23503');
 PERFORM pg_temp.expect_rejection(format('INSERT INTO jobs.attempt_outputs(org_id,job_id,attempt_id,output_no) VALUES(%L,%L,%L,0)',oa,j,att),'23505');
 PERFORM pg_temp.expect_rejection(format('UPDATE jobs.attempt_outputs SET status=''SUCCEEDED'',reported_at=now() WHERE attempt_id=%L AND output_no=0',att),'23514');
 INSERT INTO assets.media_assets(id,org_id,kind,origin,status) VALUES(asset,oa,'IMAGE','GENERATED','QUARANTINED');
 INSERT INTO assets.upload_sessions(id,org_id,asset_id,expected_bytes,status,expires_at) VALUES(upl,oa,asset,100,'UPLOADED',now()+interval '5 minutes');
 UPDATE jobs.attempt_outputs SET status='SUCCEEDED',upload_id=upl,reported_at=now() WHERE attempt_id=att AND output_no=0;
 UPDATE jobs.attempt_outputs SET status='FAILED',error_code='MOCK_FAILURE',reported_at=now() WHERE attempt_id=att AND output_no=1;
 PERFORM pg_temp.expect_rejection(format('UPDATE jobs.attempt_outputs SET status=''ASSIGNED'',reported_at=NULL WHERE attempt_id=%L AND output_no=0',att),'P0001');
 INSERT INTO jobs.attempt_outputs(org_id,job_id,attempt_id,output_no) VALUES(oa,j,retry,1);
 PERFORM pg_temp.expect_rejection(format('UPDATE jobs.attempt_outputs SET upload_id=%L WHERE attempt_id=%L AND output_no=1',upl,retry),'23505');
 -- Published plan price, model child, provider and budget policy snapshots immutable.
 INSERT INTO commerce.subscription_plans(id,code,name) VALUES(plan,'test-plan','Test plan');
 INSERT INTO commerce.plan_versions(id,plan_id,version,display_name,entitlements,allocation_frequency,allocation_units)
 VALUES(version1,plan,1,'Test plan','{}','MONTHLY',1000);
 INSERT INTO commerce.plan_prices(id,plan_version_id,region,currency,billing_interval,amount_minor,tax_inclusive)
 VALUES(price,version1,'IN','INR','MONTHLY',100,false);
 UPDATE commerce.plan_versions SET status='PUBLISHED',effective_at=now(),published_at=now() WHERE id=version1;
 PERFORM pg_temp.expect_rejection(format('UPDATE commerce.plan_prices SET amount_minor=200 WHERE id=%L',price),'P0001');
 PERFORM pg_temp.expect_rejection(format('UPDATE commerce.plan_versions SET allocation_units=2000 WHERE id=%L',version1),'P0001');
 PERFORM pg_temp.expect_rejection(format('UPDATE catalog.model_workflows SET workflow_ref=''changed'' WHERE id=%L',wf),'P0001');
 UPDATE commerce.plan_versions SET status='ARCHIVED' WHERE id=version1;
 PERFORM pg_temp.expect_rejection(format('DELETE FROM commerce.plan_versions WHERE id=%L',version1),'P0001');
 INSERT INTO compute.gpu_providers(id,code,kind,enabled) VALUES(gp,'synthetic','MOCK',true);
 INSERT INTO compute.gpu_provider_versions(id,provider_id,version,enabled,regions) VALUES(gpv,gp,1,true,'[]');
 UPDATE compute.gpu_provider_versions SET status='PUBLISHED',effective_at=now(),published_at=now() WHERE id=gpv;
 PERFORM pg_temp.expect_rejection(format('UPDATE compute.gpu_provider_versions SET enabled=false WHERE id=%L',gpv),'P0001');
 INSERT INTO compute.gpu_budget_policy_versions(id,scope,currency,version,hourly_minor,daily_minor,monthly_minor,max_workers,provisioning_enabled)
 VALUES(budget,'mock','INR',1,0,0,0,1,false),(budget2,'other','INR',1,0,0,0,1,false);
 UPDATE compute.gpu_budget_policy_versions SET status='PUBLISHED',effective_at=now(),published_at=now() WHERE id IN (budget,budget2);
 PERFORM pg_temp.expect_rejection(format('UPDATE compute.gpu_budget_policy_versions SET hourly_minor=100 WHERE id=%L',budget),'P0001');
 INSERT INTO compute.infrastructure_budgets(id,scope,currency,policy_version_id,window_start,window_end,limit_minor)
 VALUES(win,'mock','INR',budget,now(),now()+interval '1 hour',0);
 PERFORM pg_temp.expect_rejection(format('INSERT INTO compute.spending_reservations(id,budget_id,scope,currency,policy_version_id,amount_minor,status,expires_at) VALUES(%L,%L,''mock'',''INR'',%L,0,''ACTIVE'',now()+interval ''5 minutes'')',spr,win,budget2),'23503');
 INSERT INTO compute.spending_reservations(id,budget_id,scope,currency,policy_version_id,amount_minor,status,expires_at)
 VALUES(spr,win,'mock','INR',budget,0,'ACTIVE',now()+interval '5 minutes');
 RAISE NOTICE 'PASS: refresh family, verified deletion boundaries, credit provenance, payment-to-order, attempt-output history, published version and scoped budget constraints';
END;
$$;
ROLLBACK;
