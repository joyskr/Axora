-- D-101 additive target DDL; apply after immutable Phase 2 schema in disposable CI only.
-- UUIDv7 assigned by server. Service guards and locking specified in LEARNING.md.
BEGIN;
CREATE SCHEMA learning;

CREATE TABLE learning.consent_grants (
 id uuid PRIMARY KEY, org_id uuid NOT NULL, user_id uuid NOT NULL,
 notice_version text NOT NULL CHECK(length(notice_version) BETWEEN 1 AND 64),
 granted_at timestamptz NOT NULL, revoked_at timestamptz,
 UNIQUE(org_id,user_id,id),
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id),
 CHECK(revoked_at IS NULL OR revoked_at>=granted_at)
);
CREATE UNIQUE INDEX learning_one_active_grant ON learning.consent_grants(org_id,user_id) WHERE revoked_at IS NULL;

-- Exact verified route; provider identity is a server adapter route identifier, never user input.
CREATE TABLE learning.route_permissions (
 id uuid PRIMARY KEY, model_version_id uuid NOT NULL, workflow_id uuid NOT NULL,
 route_key text NOT NULL CHECK(length(route_key) BETWEEN 1 AND 128),
 evidence_ref text NOT NULL CHECK(length(evidence_ref)>0),
 verified_by uuid NOT NULL REFERENCES iam.users(id),
 verified_at timestamptz NOT NULL, valid_until timestamptz NOT NULL, revoked_at timestamptz,
 UNIQUE(id,model_version_id,workflow_id,route_key),
 FOREIGN KEY(model_version_id,workflow_id) REFERENCES catalog.model_workflows(model_version_id,id),
 CHECK(valid_until>verified_at), CHECK(revoked_at IS NULL OR revoked_at>=verified_at)
);
-- Only consented, eligible jobs; raw inputs are referenced by the existing immutable quote.
CREATE TABLE learning.eligible_jobs (
 org_id uuid NOT NULL, user_id uuid NOT NULL, job_id uuid NOT NULL,
 consent_id uuid NOT NULL, permission_id uuid NOT NULL,
 model_version_id uuid NOT NULL, workflow_id uuid NOT NULL, route_key text NOT NULL,
 captured_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 PRIMARY KEY(org_id,user_id,job_id), UNIQUE(org_id,user_id,consent_id,job_id),
 FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),
 FOREIGN KEY(org_id,user_id,consent_id) REFERENCES learning.consent_grants(org_id,user_id,id),
 FOREIGN KEY(permission_id,model_version_id,workflow_id,route_key) REFERENCES learning.route_permissions(id,model_version_id,workflow_id,route_key),
 CHECK(expires_at>captured_at)
);
CREATE INDEX learning_job_expiry ON learning.eligible_jobs(expires_at);
CREATE TABLE learning.preference_events (
 id uuid PRIMARY KEY, org_id uuid NOT NULL, user_id uuid NOT NULL, consent_id uuid NOT NULL,
 job_id uuid NOT NULL, output_no integer NOT NULL CHECK(output_no>=0),
 compared_output_no integer CHECK(compared_output_no>=0), downstream_job_id uuid,
 signal text NOT NULL CHECK(signal IN ('CHOSEN','REJECTED','PREFERRED_PAIR','UPSCALE_REQUESTED','UPSCALE_COMPLETED','FAVORITED','UNFAVORITED','DOWNLOAD_GRANTED','REUSED')),
 source text NOT NULL CHECK(source IN ('EXPLICIT','SERVER_ACTION')),
 reason_code text CHECK(reason_code IN ('PROMPT_MISMATCH','QUALITY','ARTIFACTS','MOTION','COMPOSITION','STYLE','OTHER')),
 occurred_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 dedupe_key text NOT NULL CHECK(length(dedupe_key) BETWEEN 1 AND 128),
 UNIQUE(org_id,user_id,consent_id,dedupe_key),
 FOREIGN KEY(org_id,user_id,consent_id,job_id) REFERENCES learning.eligible_jobs(org_id,user_id,consent_id,job_id) ON DELETE CASCADE,
 FOREIGN KEY(org_id,job_id,output_no) REFERENCES jobs.job_outputs(org_id,job_id,output_no),
 FOREIGN KEY(org_id,job_id,compared_output_no) REFERENCES jobs.job_outputs(org_id,job_id,output_no),
 FOREIGN KEY(org_id,downstream_job_id) REFERENCES jobs.generation_jobs(org_id,id),
 CHECK(expires_at>occurred_at),
 CHECK((signal='PREFERRED_PAIR')=(compared_output_no IS NOT NULL)),
 CHECK(compared_output_no IS NULL OR compared_output_no<>output_no),
 CHECK((source='EXPLICIT')=(signal IN ('CHOSEN','REJECTED','PREFERRED_PAIR'))),
 CHECK(reason_code IS NULL OR signal IN ('REJECTED','PREFERRED_PAIR')),
 CHECK((signal IN ('UPSCALE_REQUESTED','UPSCALE_COMPLETED','REUSED'))=(downstream_job_id IS NOT NULL))
);
CREATE INDEX learning_event_expiry ON learning.preference_events(expires_at);
CREATE TABLE learning.prompt_revisions (
 id uuid PRIMARY KEY, org_id uuid NOT NULL, user_id uuid NOT NULL, consent_id uuid NOT NULL,
 original_job_id uuid NOT NULL, revised_job_id uuid NOT NULL,
 occurred_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 UNIQUE(org_id,user_id,consent_id,original_job_id,revised_job_id),
 FOREIGN KEY(org_id,user_id,consent_id,original_job_id) REFERENCES learning.eligible_jobs(org_id,user_id,consent_id,job_id) ON DELETE CASCADE,
 FOREIGN KEY(org_id,user_id,consent_id,revised_job_id) REFERENCES learning.eligible_jobs(org_id,user_id,consent_id,job_id) ON DELETE CASCADE,
 CHECK(original_job_id<>revised_job_id), CHECK(expires_at>occurred_at)
);
CREATE INDEX learning_revision_expiry ON learning.prompt_revisions(expires_at);
REVOKE ALL ON SCHEMA learning FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA learning FROM PUBLIC;
COMMIT;
