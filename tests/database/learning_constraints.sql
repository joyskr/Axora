-- Disposable PostgreSQL, after baseline and D-101 target DDL.
BEGIN;
CREATE FUNCTION pg_temp.uid(n integer) RETURNS uuid LANGUAGE sql IMMUTABLE AS $$
 SELECT ('018f0000-0000-7000-8000-'||lpad(n::text,12,'0'))::uuid;
$$;
CREATE FUNCTION pg_temp.reject(stmt text, expected text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 BEGIN EXECUTE stmt; EXCEPTION WHEN OTHERS THEN
 IF SQLSTATE=expected THEN RETURN; END IF; RAISE; END;
 RAISE EXCEPTION 'Unexpected acceptance: %',stmt;
END; $$;
DO $$
DECLARE
 u uuid:=pg_temp.uid(1); v uuid:=pg_temp.uid(2); o uuid:=pg_temp.uid(3); p uuid:=pg_temp.uid(4);
 m uuid:=pg_temp.uid(5); mv uuid:=pg_temp.uid(6); w uuid:=pg_temp.uid(7); r uuid:=pg_temp.uid(8); rv uuid:=pg_temp.uid(9);
 q uuid:=pg_temp.uid(10); j uuid:=pg_temp.uid(11); c uuid:=pg_temp.uid(12); a uuid:=pg_temp.uid(13);
 exp timestamptz:=now()+interval '1 hour'; n integer;
BEGIN
 SELECT count(*) INTO n FROM information_schema.tables WHERE table_schema='learning' AND table_type='BASE TABLE';
 IF n<>5 THEN RAISE EXCEPTION 'Expected 5 learning tables, got %',n; END IF;
 INSERT INTO iam.users(id,email_normalized,status) VALUES(u,'learn-a@example.invalid','ACTIVE'),(v,'learn-b@example.invalid','ACTIVE');
 INSERT INTO iam.organizations(id,owner_user_id,kind,name,status) VALUES(o,u,'PERSONAL','A','ACTIVE'),(p,v,'PERSONAL','B','ACTIVE');
 INSERT INTO iam.organization_members(org_id,user_id,role) VALUES(o,u,'OWNER'),(p,v,'OWNER');
 INSERT INTO catalog.ai_models(id,code,name) VALUES(m,'learn-mock','Mock');
 INSERT INTO catalog.model_versions(id,model_id,version,config_version,display_name,capabilities,parameter_schema) VALUES(mv,m,'1',1,'Mock','{}','{}');
 INSERT INTO catalog.model_workflows(id,model_version_id,version,adapter,workflow_ref,sha256) VALUES(w,mv,1,'mock','mock',repeat('0',64));
 INSERT INTO catalog.pricing_rules VALUES(r,mv,'learn-mock');
 INSERT INTO catalog.pricing_rule_versions(id,rule_id,version,rules) VALUES(rv,r,1,'{}');
 INSERT INTO jobs.generation_quotes(id,org_id,requester_id,model_version_id,workflow_id,pricing_version_id,funding_class,generation_type,output_count,max_units,spec,entitlement_snapshot,retention_snapshot,estimated_storage_bytes,expires_at,created_at)
 VALUES(q,o,u,mv,w,rv,'PAID','TEXT_TO_IMAGE',2,1000,'{}','{}','{}',100,exp,now());
 INSERT INTO jobs.generation_jobs(id,org_id,quote_id,requester_id,status,deadline,accepted_at) VALUES(j,o,q,u,'COMPLETED',exp,now());
 INSERT INTO jobs.job_outputs(id,org_id,job_id,output_no,status) VALUES(pg_temp.uid(14),o,j,0,'SUCCEEDED'),(pg_temp.uid(15),o,j,1,'SUCCEEDED');
 INSERT INTO learning.consent_grants VALUES(c,o,u,'notice-1',now(),NULL);
 PERFORM pg_temp.reject(format('INSERT INTO learning.consent_grants VALUES(%L,%L,%L,''notice-1'',now(),NULL)',pg_temp.uid(16),o,u),'23505');
 PERFORM pg_temp.reject(format('INSERT INTO learning.consent_grants VALUES(%L,%L,%L,''notice-1'',now(),NULL)',pg_temp.uid(16),p,u),'23503');
 INSERT INTO learning.route_permissions VALUES(a,mv,w,'synthetic-route','synthetic-evidence',u,now(),exp,NULL);
 INSERT INTO learning.eligible_jobs VALUES(o,u,j,c,a,mv,w,'synthetic-route',now(),exp);
 PERFORM pg_temp.reject(format('INSERT INTO learning.eligible_jobs VALUES(%L,%L,%L,%L,%L,%L,%L,''synthetic-route'',now(),now()+interval ''1 hour'')',p,v,j,c,a,mv,w),'23503');
 INSERT INTO learning.preference_events(id,org_id,user_id,consent_id,job_id,output_no,compared_output_no,signal,source,occurred_at,expires_at,dedupe_key)
 VALUES(pg_temp.uid(17),o,u,c,j,0,1,'PREFERRED_PAIR','EXPLICIT',now(),exp,'pair-1');
 PERFORM pg_temp.reject(format('UPDATE learning.preference_events SET compared_output_no=0 WHERE id=%L',pg_temp.uid(17)),'23514');
 PERFORM pg_temp.reject(format('UPDATE learning.preference_events SET compared_output_no=9 WHERE id=%L',pg_temp.uid(17)),'23503');
 PERFORM pg_temp.reject(format('UPDATE learning.preference_events SET source=''SERVER_ACTION'' WHERE id=%L',pg_temp.uid(17)),'23514');
 PERFORM pg_temp.reject(format('UPDATE learning.preference_events SET expires_at=occurred_at WHERE id=%L',pg_temp.uid(17)),'23514');
 PERFORM pg_temp.reject(format('INSERT INTO learning.prompt_revisions VALUES(%L,%L,%L,%L,%L,%L,now(),now()+interval ''1 hour'')',pg_temp.uid(18),o,u,c,j,j),'23514');
 UPDATE learning.consent_grants SET revoked_at=now() WHERE id=c;
 DELETE FROM learning.eligible_jobs WHERE org_id=o AND user_id=u AND job_id=j;
 IF EXISTS(SELECT FROM learning.preference_events) THEN RAISE EXCEPTION 'Cascade cleanup failed'; END IF;
 INSERT INTO learning.consent_grants VALUES(pg_temp.uid(19),o,u,'notice-1',now(),NULL);
 RAISE NOTICE 'PASS learning table inventory, scoped consent/eligibility, active grant uniqueness, explicit pair constraints, expiry, revision self-link rejection and purge cascade';
END; $$;
ROLLBACK;
