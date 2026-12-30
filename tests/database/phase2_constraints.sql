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
  IF n <> 101 THEN RAISE EXCEPTION 'Expected 101 tables, got %', n; END IF;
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
  PERFORM pg_temp.expect_rejection(format('UPDATE commerce.credit_allocations SET expires_at=issued_at+interval ''1 day'' WHERE id=%L',a),'23514');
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
  INSERT INTO catalog.model_versions(id,model_id,version,capabilities,parameter_schema) VALUES(mv,model,'1','{}','{}');
  INSERT INTO catalog.model_workflows(id,model_version_id,version,adapter,workflow_ref,sha256) VALUES(wf,mv,1,'mock','mock',repeat('0',64));
  INSERT INTO catalog.pricing_rules VALUES(pr,mv,'mock');
  INSERT INTO catalog.pricing_rule_versions(id,rule_id,version,rules,effective_at) VALUES(pv,pr,1,'{}',now());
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
ROLLBACK;
