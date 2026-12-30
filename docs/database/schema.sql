-- Axora Phase 2 review draft; PostgreSQL 17 target. NOT an applied migration.
-- UUIDv7 generated and validated by application. No GPU worker DB grants.
BEGIN;
CREATE SCHEMA iam;
CREATE SCHEMA commerce;
CREATE SCHEMA catalog;
CREATE SCHEMA assets;
CREATE SCHEMA jobs;
CREATE SCHEMA compute;
CREATE SCHEMA ops;

CREATE TABLE iam.users (
  id uuid PRIMARY KEY, email_normalized text NOT NULL UNIQUE, password_hash text,
  display_name text, email_verified_at timestamptz, status text NOT NULL CHECK(status IN ('ACTIVE','DEACTIVATED','DELETED','RESTRICTED')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE iam.organizations (
  id uuid PRIMARY KEY, owner_user_id uuid NOT NULL REFERENCES iam.users(id), kind text NOT NULL CHECK(kind IN ('PERSONAL','BUSINESS')),
  name text NOT NULL, status text NOT NULL CHECK(status IN ('ACTIVE','DEACTIVATED','DELETED','RESTRICTED')), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX one_personal_org_per_user ON iam.organizations(owner_user_id) WHERE kind='PERSONAL';
CREATE TABLE iam.organization_members (
  org_id uuid NOT NULL REFERENCES iam.organizations(id), user_id uuid NOT NULL REFERENCES iam.users(id),
  role text NOT NULL CHECK(role IN ('OWNER','ADMIN','EDITOR','VIEWER','BILLING_MANAGER')),
  active boolean NOT NULL DEFAULT true, PRIMARY KEY(org_id,user_id)
);
CREATE TABLE iam.roles (code text PRIMARY KEY, protected boolean NOT NULL DEFAULT true);
CREATE TABLE iam.permissions (code text PRIMARY KEY);
CREATE TABLE iam.role_permissions (role_code text REFERENCES iam.roles(code),permission_code text REFERENCES iam.permissions(code),PRIMARY KEY(role_code,permission_code));
CREATE TABLE iam.user_roles (user_id uuid REFERENCES iam.users(id),role_code text REFERENCES iam.roles(code),PRIMARY KEY(user_id,role_code));
CREATE TABLE iam.sessions (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES iam.users(id), family_id uuid NOT NULL,
 refresh_token_hash text NOT NULL UNIQUE, expires_at timestamptz NOT NULL, revoked_at timestamptz, rotated_at timestamptz,
 mfa_verified_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(), CHECK(expires_at>created_at)
);
CREATE INDEX sessions_user_expiry_idx ON iam.sessions(user_id,expires_at);
CREATE TABLE iam.auth_challenges (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES iam.users(id), purpose text NOT NULL, secret_hash text,
 expires_at timestamptz NOT NULL, consumed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE iam.mfa_factors (
 id uuid PRIMARY KEY,user_id uuid NOT NULL REFERENCES iam.users(id), kind text NOT NULL, secret_ref text NOT NULL,
 verified_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE iam.user_preferences (
 user_id uuid PRIMARY KEY REFERENCES iam.users(id), theme text NOT NULL CHECK(theme IN ('DARK','LIGHT','SYSTEM')),
 locale text NOT NULL, consent_version text, consent_at timestamptz
);
CREATE TABLE ops.audit_logs (
 id uuid PRIMARY KEY, actor_user_id uuid REFERENCES iam.users(id),org_id uuid REFERENCES iam.organizations(id),
 actor_service text, action text NOT NULL, target_type text NOT NULL,target_id uuid, reason text, request_id uuid NOT NULL,
 metadata jsonb NOT NULL DEFAULT '{}', occurred_at timestamptz NOT NULL DEFAULT now(), CHECK(actor_user_id IS NOT NULL OR actor_service IS NOT NULL)
);
CREATE TABLE ops.idempotency_records (
 scope text NOT NULL,operation text NOT NULL,key text NOT NULL, request_hash text NOT NULL,
 resource_id uuid, response_status integer, response_body jsonb, expires_at timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(scope,operation,key)
);
CREATE TABLE ops.feature_flags (key text PRIMARY KEY, enabled boolean NOT NULL, updated_at timestamptz NOT NULL, updated_by uuid REFERENCES iam.users(id));
CREATE TABLE ops.outbox_events (
 id uuid PRIMARY KEY,event_type text NOT NULL,schema_version integer NOT NULL CHECK(schema_version>0),correlation_id uuid NOT NULL,
 aggregate_id uuid NOT NULL,aggregate_revision bigint NOT NULL CHECK(aggregate_revision>=0),payload jsonb NOT NULL,
 occurred_at timestamptz NOT NULL, published_at timestamptz, attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0)
);
CREATE INDEX outbox_unpublished ON ops.outbox_events(occurred_at) WHERE published_at IS NULL;
CREATE TABLE ops.inbox_events (
 consumer text NOT NULL,event_id uuid NOT NULL,processed_at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(consumer,event_id)
);
CREATE TABLE ops.deletion_requests (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),user_id uuid NOT NULL REFERENCES iam.users(id),
 status text NOT NULL CHECK(status IN ('REQUESTED','DEACTIVATED','RECOVERED','IRREVERSIBLE_CLEANUP','COMPLETED')),
 verified_at timestamptz,deactivated_at timestamptz,recovery_deadline timestamptz,recovered_at timestamptz,completed_at timestamptz,
 CHECK(recovery_deadline IS NULL OR recovery_deadline=deactivated_at+interval '720 hours')
);
CREATE UNIQUE INDEX deletion_active ON ops.deletion_requests(user_id) WHERE status IN ('REQUESTED','DEACTIVATED','IRREVERSIBLE_CLEANUP');
CREATE TABLE ops.cleanup_jobs (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),target_type text NOT NULL,target_id uuid NOT NULL,
 status text NOT NULL CHECK(status IN ('PENDING','RUNNING','RETRY','VERIFIED','FAILED')),due_at timestamptz NOT NULL,
 attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0),verified_at timestamptz,UNIQUE(target_type,target_id)
);
CREATE TABLE ops.retention_holds (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),target_type text NOT NULL,target_id uuid NOT NULL,
 reason text NOT NULL, authorized_by uuid NOT NULL REFERENCES iam.users(id),until_at timestamptz, released_at timestamptz
);

CREATE TABLE commerce.billing_accounts (
 id uuid PRIMARY KEY,org_id uuid NOT NULL UNIQUE REFERENCES iam.organizations(id), region text NOT NULL,currency char(3) NOT NULL,billing_profile jsonb NOT NULL DEFAULT '{}',UNIQUE(org_id,id)
);
CREATE TABLE commerce.subscription_plans (id uuid PRIMARY KEY,code text NOT NULL UNIQUE,name text NOT NULL, archived_at timestamptz);
CREATE TABLE commerce.plan_versions (
 id uuid PRIMARY KEY,plan_id uuid NOT NULL REFERENCES commerce.subscription_plans(id),version integer NOT NULL CHECK(version>0),
 status text NOT NULL CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),effective_at timestamptz,entitlements jsonb NOT NULL,
 allocation_frequency text NOT NULL CHECK(allocation_frequency IN ('MONTHLY','QUARTERLY','ANNUAL')),
 allocation_units bigint NOT NULL CHECK(allocation_units>=0),UNIQUE(plan_id,version)
);
CREATE TABLE commerce.plan_prices (
 id uuid PRIMARY KEY,plan_version_id uuid NOT NULL REFERENCES commerce.plan_versions(id),region text NOT NULL,currency char(3) NOT NULL,
 billing_interval text NOT NULL CHECK(billing_interval IN ('MONTHLY','ANNUAL')),amount_minor bigint NOT NULL CHECK(amount_minor>=0),tax_inclusive boolean NOT NULL,
 UNIQUE(plan_version_id,region,currency,billing_interval)
);
CREATE TABLE commerce.credit_packs (id uuid PRIMARY KEY,code text NOT NULL UNIQUE,archived_at timestamptz);
CREATE TABLE commerce.credit_pack_versions (
 id uuid PRIMARY KEY,pack_id uuid NOT NULL REFERENCES commerce.credit_packs(id),version integer NOT NULL CHECK(version>0),
 credit_units bigint NOT NULL CHECK(credit_units>0),amount_minor bigint NOT NULL CHECK(amount_minor>0),
 currency char(3) NOT NULL,region text NOT NULL,effective_at timestamptz NOT NULL,UNIQUE(pack_id,version,region,currency)
);
CREATE TABLE commerce.promotional_campaigns (
 id uuid PRIMARY KEY,version integer NOT NULL CHECK(version>0),code text NOT NULL,enabled boolean NOT NULL,
 rules jsonb NOT NULL, budget_units bigint CHECK(budget_units>=0),starts_at timestamptz NOT NULL,ends_at timestamptz,
 UNIQUE(code,version),CHECK(ends_at IS NULL OR ends_at>starts_at)
);
CREATE TABLE commerce.promotion_grants (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),user_id uuid NOT NULL REFERENCES iam.users(id),
 campaign_id uuid NOT NULL REFERENCES commerce.promotional_campaigns(id),eligibility_key text NOT NULL,units bigint NOT NULL CHECK(units>0),
 granted_at timestamptz NOT NULL, UNIQUE(org_id,id), UNIQUE(campaign_id,eligibility_key)
);
CREATE TABLE commerce.subscriptions (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),billing_account_id uuid NOT NULL,
 status text NOT NULL CHECK(status IN ('PENDING','ACTIVE','PAST_DUE','EXPIRED','CANCELLED')),auto_renew boolean NOT NULL DEFAULT false,
 billing_anchor timestamptz NOT NULL,revision bigint NOT NULL DEFAULT 0 CHECK(revision>=0), UNIQUE(org_id,id),
 FOREIGN KEY(org_id,billing_account_id) REFERENCES commerce.billing_accounts(org_id,id)
);
CREATE UNIQUE INDEX one_live_subscription ON commerce.subscriptions(org_id) WHERE status IN ('PENDING','ACTIVE','PAST_DUE');
CREATE TABLE commerce.subscription_periods (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,subscription_id uuid NOT NULL,plan_version_id uuid NOT NULL REFERENCES commerce.plan_versions(id),
 price_id uuid REFERENCES commerce.plan_prices(id),starts_at timestamptz NOT NULL,ends_at timestamptz NOT NULL,
 billing_interval text NOT NULL CHECK(billing_interval IN ('MONTHLY','ANNUAL')),charge_minor bigint NOT NULL CHECK(charge_minor>=0),
 currency char(3) NOT NULL,entitlement_snapshot jsonb NOT NULL,UNIQUE(org_id,id),UNIQUE(subscription_id,starts_at),
 FOREIGN KEY(org_id,subscription_id) REFERENCES commerce.subscriptions(org_id,id),CHECK(ends_at>starts_at)
);
CREATE TABLE commerce.subscription_changes (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,subscription_id uuid NOT NULL,target_plan_version_id uuid REFERENCES commerce.plan_versions(id),
 kind text NOT NULL CHECK(kind IN ('UPGRADE','DOWNGRADE','INTERVAL_CHANGE','CANCEL','RENEWAL_PRICE')),
 status text NOT NULL CHECK(status IN ('REQUESTED','SCHEDULED','PENDING_PAYMENT','APPLIED','BLOCKED','CANCELLED','FAILED')),
 effective_at timestamptz NOT NULL,quote_snapshot jsonb NOT NULL, UNIQUE(org_id,id),
 FOREIGN KEY(org_id,subscription_id) REFERENCES commerce.subscriptions(org_id,id)
);
CREATE TABLE commerce.allocation_cycles (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,period_id uuid NOT NULL,cycle_no integer NOT NULL CHECK(cycle_no>=0),
 starts_at timestamptz NOT NULL,ends_at timestamptz NOT NULL,units bigint NOT NULL CHECK(units>=0), issued_at timestamptz,
 UNIQUE(org_id,id),UNIQUE(period_id,cycle_no),FOREIGN KEY(org_id,period_id) REFERENCES commerce.subscription_periods(org_id,id),CHECK(ends_at>starts_at)
);
CREATE TABLE commerce.payment_providers (id uuid PRIMARY KEY,code text NOT NULL UNIQUE,enabled boolean NOT NULL,secret_ref text);
CREATE TABLE commerce.purchase_orders (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,billing_account_id uuid NOT NULL,kind text NOT NULL CHECK(kind IN ('SUBSCRIPTION','CREDIT_PACK','CUSTOM_CREDITS','UPGRADE','RENEWAL')),
 status text NOT NULL CHECK(status IN ('PENDING','FULFILLED','EXPIRED','CANCELLED')),amount_minor bigint NOT NULL CHECK(amount_minor>=0),currency char(3) NOT NULL,
 snapshot jsonb NOT NULL,expires_at timestamptz NOT NULL,fulfilled_at timestamptz,UNIQUE(org_id,id),
 FOREIGN KEY(org_id,billing_account_id) REFERENCES commerce.billing_accounts(org_id,id)
);
CREATE TABLE commerce.payment_attempts (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,order_id uuid NOT NULL,provider_id uuid NOT NULL REFERENCES commerce.payment_providers(id),
 provider_ref text,status text NOT NULL CHECK(status IN ('CREATED','PENDING','SUCCEEDED','FAILED','EXPIRED')),
 created_at timestamptz NOT NULL DEFAULT now(),UNIQUE(org_id,id),UNIQUE(provider_id,provider_ref),
 FOREIGN KEY(org_id,order_id) REFERENCES commerce.purchase_orders(org_id,id)
);
CREATE TABLE commerce.payment_transactions (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,attempt_id uuid NOT NULL,provider_id uuid NOT NULL REFERENCES commerce.payment_providers(id),
 provider_transaction_ref text NOT NULL,amount_minor bigint NOT NULL CHECK(amount_minor>=0),currency char(3) NOT NULL,
 verified_at timestamptz NOT NULL,UNIQUE(org_id,id),UNIQUE(provider_id,provider_transaction_ref),
 FOREIGN KEY(org_id,attempt_id) REFERENCES commerce.payment_attempts(org_id,id)
);
CREATE TABLE commerce.payment_events (
 provider_id uuid REFERENCES commerce.payment_providers(id),provider_event_id text NOT NULL, verified_at timestamptz NOT NULL,
 event_type text NOT NULL,payload_hash text NOT NULL,processed_at timestamptz,PRIMARY KEY(provider_id,provider_event_id)
);
CREATE TABLE commerce.order_fulfillments (
 org_id uuid NOT NULL,order_id uuid PRIMARY KEY,payment_id uuid NOT NULL UNIQUE,fulfilled_at timestamptz NOT NULL,
 FOREIGN KEY(org_id,order_id) REFERENCES commerce.purchase_orders(org_id,id),FOREIGN KEY(org_id,payment_id) REFERENCES commerce.payment_transactions(org_id,id)
);
CREATE TABLE commerce.refunds (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,payment_id uuid NOT NULL,amount_minor bigint NOT NULL CHECK(amount_minor>0),
 currency char(3) NOT NULL,reason_code text NOT NULL,reason_detail text NOT NULL,status text NOT NULL CHECK(status IN ('REQUESTED','UNDER_REVIEW','APPROVED','PROCESSING','COMPLETED','FAILED','REJECTED')),
 approved_by uuid REFERENCES iam.users(id),provider_ref text,UNIQUE(org_id,id),FOREIGN KEY(org_id,payment_id) REFERENCES commerce.payment_transactions(org_id,id)
);
CREATE TABLE commerce.chargebacks (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,payment_id uuid NOT NULL,provider_dispute_ref text NOT NULL UNIQUE,
 status text NOT NULL CHECK(status IN ('OPEN','UNDER_REVIEW','WON','LOST')),amount_minor bigint NOT NULL CHECK(amount_minor>0),
 deficit_units bigint NOT NULL DEFAULT 0 CHECK(deficit_units>=0),UNIQUE(org_id,id),FOREIGN KEY(org_id,payment_id) REFERENCES commerce.payment_transactions(org_id,id)
);
CREATE TABLE commerce.tax_rules (
 id uuid PRIMARY KEY,jurisdiction text NOT NULL,version integer NOT NULL CHECK(version>0),rules jsonb NOT NULL,effective_at timestamptz NOT NULL,
 UNIQUE(jurisdiction,version)
);
CREATE TABLE commerce.invoices (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,order_id uuid NOT NULL,invoice_number text NOT NULL UNIQUE,currency char(3) NOT NULL,
 total_minor bigint NOT NULL CHECK(total_minor>=0),tax_minor bigint NOT NULL CHECK(tax_minor>=0),issued_at timestamptz NOT NULL,
 issued_identity jsonb NOT NULL,issued_tax_snapshot jsonb NOT NULL,pdf_object_key text NOT NULL,UNIQUE(org_id,id),
 FOREIGN KEY(org_id,order_id) REFERENCES commerce.purchase_orders(org_id,id)
);
CREATE TABLE commerce.invoice_items (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,invoice_id uuid NOT NULL,description text NOT NULL,
 amount_minor bigint NOT NULL CHECK(amount_minor>=0),tax_minor bigint NOT NULL CHECK(tax_minor>=0),
 FOREIGN KEY(org_id,invoice_id) REFERENCES commerce.invoices(org_id,id)
);
CREATE TABLE commerce.credit_notes (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,invoice_id uuid NOT NULL,refund_id uuid,number text NOT NULL UNIQUE,
 amount_minor bigint NOT NULL CHECK(amount_minor>0),currency char(3) NOT NULL,issued_at timestamptz NOT NULL, snapshot jsonb NOT NULL,
 FOREIGN KEY(org_id,invoice_id) REFERENCES commerce.invoices(org_id,id),FOREIGN KEY(org_id,refund_id) REFERENCES commerce.refunds(org_id,id)
);
CREATE TABLE commerce.reconciliation_records (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),payment_id uuid, status text NOT NULL,reason text NOT NULL,
 details jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz,
 FOREIGN KEY(org_id,payment_id) REFERENCES commerce.payment_transactions(org_id,id)
);
CREATE TABLE commerce.credit_wallets (
 id uuid PRIMARY KEY,org_id uuid NOT NULL UNIQUE REFERENCES iam.organizations(id),revision bigint NOT NULL DEFAULT 0,UNIQUE(org_id,id)
);
CREATE TABLE commerce.credit_allocations (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,wallet_id uuid NOT NULL,kind text NOT NULL CHECK(kind IN ('SUBSCRIPTION','PURCHASED','FREE','PROMOTIONAL','COMPENSATION')),
 funding_class text NOT NULL CHECK(funding_class IN ('PAID','PROMOTIONAL')),
 original_kind text NOT NULL CHECK(original_kind IN ('SUBSCRIPTION','PURCHASED','FREE','PROMOTIONAL')),
 granted_units bigint NOT NULL CHECK(granted_units>0),issued_at timestamptz NOT NULL,expires_at timestamptz,
 payment_id uuid,cycle_id uuid,promo_grant_id uuid,source_allocation_id uuid,source_key text NOT NULL,
 UNIQUE(org_id,id),UNIQUE(org_id,source_key),FOREIGN KEY(org_id,wallet_id) REFERENCES commerce.credit_wallets(org_id,id),
 FOREIGN KEY(org_id,payment_id) REFERENCES commerce.payment_transactions(org_id,id),
 FOREIGN KEY(org_id,cycle_id) REFERENCES commerce.allocation_cycles(org_id,id),
 FOREIGN KEY(org_id,promo_grant_id) REFERENCES commerce.promotion_grants(org_id,id),
 FOREIGN KEY(org_id,source_allocation_id) REFERENCES commerce.credit_allocations(org_id,id),
 CHECK(expires_at IS NULL OR expires_at>issued_at),
 CHECK((funding_class='PAID' AND original_kind IN ('SUBSCRIPTION','PURCHASED')) OR (funding_class='PROMOTIONAL' AND original_kind IN ('FREE','PROMOTIONAL'))),
 CHECK(original_kind<>'PURCHASED' OR expires_at IS NULL)
);
CREATE INDEX allocation_selection ON commerce.credit_allocations(org_id,funding_class,expires_at,issued_at,id);
CREATE TABLE commerce.credit_balances (
 org_id uuid NOT NULL,allocation_id uuid PRIMARY KEY,available_units bigint NOT NULL CHECK(available_units>=0),
 reserved_units bigint NOT NULL CHECK(reserved_units>=0),used_units bigint NOT NULL CHECK(used_units>=0),frozen_units bigint NOT NULL CHECK(frozen_units>=0),
 expired_units bigint NOT NULL CHECK(expired_units>=0),revoked_units bigint NOT NULL CHECK(revoked_units>=0),
 FOREIGN KEY(org_id,allocation_id) REFERENCES commerce.credit_allocations(org_id,id)
);
CREATE TABLE commerce.credit_ledger_entries (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,allocation_id uuid NOT NULL,operation_id uuid NOT NULL,movement_no integer NOT NULL CHECK(movement_no>=0),
 kind text NOT NULL CHECK(kind IN ('GRANT','PURCHASE','RESERVE','SETTLE','RELEASE','RESTORE','EXPIRE','FREEZE','UNFREEZE','REVOKE','ADJUSTMENT','REVERSAL')),
 from_bucket text NOT NULL CHECK(from_bucket IN ('SOURCE','AVAILABLE','RESERVED','USED','FROZEN','EXPIRED','REVOKED')),
 to_bucket text NOT NULL CHECK(to_bucket IN ('SOURCE','AVAILABLE','RESERVED','USED','FROZEN','EXPIRED','REVOKED')),
 units bigint NOT NULL CHECK(units>0), actor_user_id uuid REFERENCES iam.users(id),job_id uuid,reason text NOT NULL,occurred_at timestamptz NOT NULL,
 UNIQUE(operation_id,movement_no),FOREIGN KEY(org_id,allocation_id) REFERENCES commerce.credit_allocations(org_id,id),CHECK(from_bucket<>to_bucket)
);
CREATE TABLE commerce.credit_restorations (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,source_allocation_id uuid NOT NULL,new_allocation_id uuid,
 operation_id uuid NOT NULL,job_id uuid NOT NULL,units bigint NOT NULL CHECK(units>0),reason text NOT NULL,
 UNIQUE(operation_id,source_allocation_id),FOREIGN KEY(org_id,source_allocation_id) REFERENCES commerce.credit_allocations(org_id,id),
 FOREIGN KEY(org_id,new_allocation_id) REFERENCES commerce.credit_allocations(org_id,id)
);

CREATE TABLE catalog.ai_models (id uuid PRIMARY KEY,code text NOT NULL UNIQUE,name text NOT NULL,enabled boolean NOT NULL DEFAULT false);
CREATE TABLE catalog.model_versions (
 id uuid PRIMARY KEY,model_id uuid NOT NULL REFERENCES catalog.ai_models(id),version text NOT NULL,capabilities jsonb NOT NULL,
 parameter_schema jsonb NOT NULL,enabled boolean NOT NULL DEFAULT false,UNIQUE(model_id,version)
);
CREATE TABLE catalog.model_licenses (
 id uuid PRIMARY KEY,model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),source_uri text NOT NULL,
 license_name text NOT NULL,license_version text,restrictions jsonb NOT NULL,approval_status text NOT NULL CHECK(approval_status IN ('PENDING','APPROVED','REJECTED','REVOKED')),
 verified_at timestamptz,verified_by uuid REFERENCES iam.users(id)
);
CREATE TABLE catalog.model_artifacts (
 id uuid PRIMARY KEY,model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),object_ref text NOT NULL,
 sha256 char(64) NOT NULL,size_bytes bigint NOT NULL CHECK(size_bytes>0),UNIQUE(model_version_id,sha256)
);
CREATE TABLE catalog.model_workflows (
 id uuid PRIMARY KEY,model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),version integer NOT NULL CHECK(version>0),
 adapter text NOT NULL,workflow_ref text NOT NULL,sha256 char(64) NOT NULL,enabled boolean NOT NULL DEFAULT false,UNIQUE(model_version_id,version),UNIQUE(model_version_id,id)
);
CREATE TABLE catalog.model_resource_profiles (
 id uuid PRIMARY KEY,model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),workflow_id uuid NOT NULL,
 min_vram_bytes bigint NOT NULL CHECK(min_vram_bytes>0),min_ram_bytes bigint NOT NULL CHECK(min_ram_bytes>0),constraints_json jsonb NOT NULL,
 FOREIGN KEY(model_version_id,workflow_id) REFERENCES catalog.model_workflows(model_version_id,id)
);
CREATE TABLE catalog.model_benchmarks (
 id uuid PRIMARY KEY,profile_id uuid NOT NULL REFERENCES catalog.model_resource_profiles(id),runtime_snapshot jsonb NOT NULL,
 result jsonb NOT NULL,measured_at timestamptz NOT NULL
);
CREATE TABLE catalog.pricing_rules (id uuid PRIMARY KEY,model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),code text NOT NULL UNIQUE);
CREATE TABLE catalog.pricing_rule_versions (
 id uuid PRIMARY KEY,rule_id uuid NOT NULL REFERENCES catalog.pricing_rules(id),version integer NOT NULL CHECK(version>0),
 rules jsonb NOT NULL,effective_at timestamptz NOT NULL,published_at timestamptz,UNIQUE(rule_id,version)
);
CREATE TABLE assets.retention_policies (
 id uuid PRIMARY KEY,code text NOT NULL,version integer NOT NULL CHECK(version>0),rules jsonb NOT NULL,UNIQUE(code,version)
);
CREATE TABLE assets.storage_usage (
 org_id uuid PRIMARY KEY REFERENCES iam.organizations(id),used_bytes bigint NOT NULL CHECK(used_bytes>=0),reserved_bytes bigint NOT NULL CHECK(reserved_bytes>=0),
 quota_bytes bigint NOT NULL CHECK(quota_bytes>=0),revision bigint NOT NULL DEFAULT 0
);
CREATE TABLE assets.projects (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),name text NOT NULL,created_by uuid NOT NULL REFERENCES iam.users(id),
 created_at timestamptz NOT NULL DEFAULT now(),deleted_at timestamptz,UNIQUE(org_id,id)
);
CREATE TABLE assets.media_assets (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),kind text NOT NULL CHECK(kind IN ('IMAGE','VIDEO','AUDIO')),
 origin text NOT NULL CHECK(origin IN ('UPLOAD','GENERATED')),status text NOT NULL CHECK(status IN ('UPLOADING','QUARANTINED','ACTIVE','EXPIRED','DELETION_REQUESTED','DELETING','DELETED')),
 policy_id uuid REFERENCES assets.retention_policies(id),expires_at timestamptz,created_at timestamptz NOT NULL DEFAULT now(),deleted_at timestamptz,UNIQUE(org_id,id)
);
CREATE INDEX media_expiry ON assets.media_assets(expires_at) WHERE status='ACTIVE';
CREATE TABLE assets.media_objects (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,asset_id uuid NOT NULL,object_key text NOT NULL UNIQUE,
 variant text NOT NULL CHECK(variant IN ('ORIGINAL','THUMBNAIL','PREVIEW')),size_bytes bigint NOT NULL CHECK(size_bytes>=0),
 content_type text NOT NULL,checksum text,deleted_at timestamptz,UNIQUE(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE assets.upload_sessions (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,asset_id uuid NOT NULL,expected_bytes bigint NOT NULL CHECK(expected_bytes>0),
 status text NOT NULL,expires_at timestamptz NOT NULL,completed_at timestamptz,FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE assets.project_assets (
 org_id uuid NOT NULL,project_id uuid NOT NULL,asset_id uuid NOT NULL,PRIMARY KEY(project_id,asset_id),
 FOREIGN KEY(org_id,project_id) REFERENCES assets.projects(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE assets.library_assets (
 org_id uuid NOT NULL,asset_id uuid NOT NULL, saved_at timestamptz NOT NULL,PRIMARY KEY(org_id,asset_id),
 FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE assets.media_favorites (
 org_id uuid NOT NULL,user_id uuid NOT NULL,asset_id uuid NOT NULL,PRIMARY KEY(user_id,asset_id),
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE assets.prompt_presets (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),name text NOT NULL,settings jsonb NOT NULL,
 created_by uuid NOT NULL REFERENCES iam.users(id),UNIQUE(org_id,id)
);

CREATE TABLE jobs.generation_quotes (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),requester_id uuid NOT NULL REFERENCES iam.users(id),
 model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),workflow_id uuid NOT NULL,pricing_version_id uuid NOT NULL REFERENCES catalog.pricing_rule_versions(id),
 funding_class text NOT NULL CHECK(funding_class IN ('PAID','PROMOTIONAL')),generation_type text NOT NULL CHECK(generation_type IN ('TEXT_TO_IMAGE','IMAGE_TO_IMAGE','IMAGE_UPSCALE','TEXT_TO_VIDEO','IMAGE_TO_VIDEO','VIDEO_TO_VIDEO')),
 output_count integer NOT NULL CHECK(output_count>0),max_units bigint NOT NULL CHECK(max_units>0),spec jsonb NOT NULL,
 entitlement_snapshot jsonb NOT NULL,retention_snapshot jsonb NOT NULL,estimated_storage_bytes bigint NOT NULL CHECK(estimated_storage_bytes>=0),
 independent_outputs boolean NOT NULL DEFAULT false,expires_at timestamptz NOT NULL,created_at timestamptz NOT NULL,UNIQUE(org_id,id),
 FOREIGN KEY(model_version_id,workflow_id) REFERENCES catalog.model_workflows(model_version_id,id),
 CHECK(funding_class<>'PROMOTIONAL' OR output_count=1),CHECK(expires_at>created_at)
);
CREATE TABLE jobs.quote_items (
 quote_id uuid NOT NULL REFERENCES jobs.generation_quotes(id),output_no integer NOT NULL CHECK(output_no>=0),units bigint NOT NULL CHECK(units>0),
 PRIMARY KEY(quote_id,output_no)
);
CREATE TABLE jobs.generation_jobs (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,quote_id uuid NOT NULL UNIQUE,requester_id uuid NOT NULL,project_id uuid,
 status text NOT NULL CHECK(status IN ('QUEUED','WAITING_FOR_GPU','IN_PROGRESS','RETRY_SCHEDULED','CANCEL_REQUESTED','FINALIZING','COMPLETED','PARTIALLY_COMPLETED','FAILED','CANCELLED')),
 revision bigint NOT NULL DEFAULT 0 CHECK(revision>=0),deadline timestamptz NOT NULL,accepted_at timestamptz NOT NULL,terminal_at timestamptz,
 settled_units bigint CHECK(settled_units>=0),UNIQUE(org_id,id),
 FOREIGN KEY(org_id,quote_id) REFERENCES jobs.generation_quotes(org_id,id),FOREIGN KEY(org_id,requester_id) REFERENCES iam.organization_members(org_id,user_id),
 FOREIGN KEY(org_id,project_id) REFERENCES assets.projects(org_id,id),CHECK(deadline>accepted_at)
);
CREATE TABLE commerce.credit_reservations (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,job_id uuid NOT NULL UNIQUE,wallet_id uuid NOT NULL,
 status text NOT NULL CHECK(status IN ('ACTIVE','SETTLED','RELEASED','RESTORED')),reserved_units bigint NOT NULL CHECK(reserved_units>0),
 created_at timestamptz NOT NULL,deadline timestamptz NOT NULL,UNIQUE(org_id,id),
 FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),FOREIGN KEY(org_id,wallet_id) REFERENCES commerce.credit_wallets(org_id,id)
);
CREATE TABLE commerce.credit_reservation_items (
 org_id uuid NOT NULL,reservation_id uuid NOT NULL,allocation_id uuid NOT NULL,priority_no integer NOT NULL CHECK(priority_no>=0),
 units bigint NOT NULL CHECK(units>0),consumed_units bigint NOT NULL DEFAULT 0 CHECK(consumed_units>=0),
 PRIMARY KEY(reservation_id,allocation_id),UNIQUE(reservation_id,priority_no),CHECK(consumed_units<=units),
 FOREIGN KEY(org_id,reservation_id) REFERENCES commerce.credit_reservations(org_id,id),FOREIGN KEY(org_id,allocation_id) REFERENCES commerce.credit_allocations(org_id,id)
);
ALTER TABLE commerce.credit_ledger_entries ADD FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id);
ALTER TABLE commerce.credit_restorations ADD FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id);
CREATE TABLE assets.storage_reservations (
 org_id uuid NOT NULL,job_id uuid PRIMARY KEY,bytes bigint NOT NULL CHECK(bytes>=0),status text NOT NULL CHECK(status IN ('ACTIVE','SETTLED','RELEASED')),
 FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id)
);
CREATE TABLE jobs.job_outputs (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,job_id uuid NOT NULL,output_no integer NOT NULL CHECK(output_no>=0),asset_id uuid,
 status text NOT NULL CHECK(status IN ('PENDING','SUCCEEDED','FAILED','BLOCKED','CANCELLED')),charge_units bigint NOT NULL DEFAULT 0 CHECK(charge_units>=0),
 UNIQUE(job_id,output_no),UNIQUE(org_id,id),FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE jobs.job_assets (
 org_id uuid NOT NULL,job_id uuid NOT NULL,asset_id uuid NOT NULL,purpose text NOT NULL CHECK(purpose IN ('REFERENCE','FIRST_FRAME','LAST_FRAME','SOURCE','OUTPUT')),
 PRIMARY KEY(job_id,asset_id,purpose),FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE jobs.job_status_history (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,job_id uuid NOT NULL,revision bigint NOT NULL,from_status text,to_status text NOT NULL,
 reason text,occurred_at timestamptz NOT NULL,UNIQUE(job_id,revision),FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id)
);
CREATE TABLE jobs.job_cancellations (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,job_id uuid NOT NULL UNIQUE,requested_by uuid NOT NULL REFERENCES iam.users(id),
 accepted_at timestamptz NOT NULL,verified_usage jsonb,charge_units bigint CHECK(charge_units>=0),FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id)
);
CREATE INDEX jobs_schedule ON jobs.generation_jobs(status,accepted_at,deadline);

CREATE TABLE compute.gpu_providers (
 id uuid PRIMARY KEY,code text NOT NULL UNIQUE,kind text NOT NULL CHECK(kind IN ('CLOUD','OWNED','MOCK')),enabled boolean NOT NULL,secret_ref text
);
CREATE TABLE compute.gpu_types (
 id uuid PRIMARY KEY,name text NOT NULL UNIQUE,vram_bytes bigint NOT NULL CHECK(vram_bytes>0),spec jsonb NOT NULL
);
CREATE TABLE compute.gpu_workers (
 id uuid PRIMARY KEY,provider_id uuid NOT NULL REFERENCES compute.gpu_providers(id),gpu_type_id uuid REFERENCES compute.gpu_types(id),
 enabled boolean NOT NULL,credential_ref text NOT NULL,capability_snapshot jsonb NOT NULL,last_seen_at timestamptz
);
CREATE TABLE compute.worker_instances (
 id uuid PRIMARY KEY,worker_id uuid NOT NULL REFERENCES compute.gpu_workers(id),external_ref text,
 status text NOT NULL CHECK(status IN ('REQUESTED','STARTING','READY','DRAINING','STOPPING','STOPPED','LOST','FAILED')),
 started_at timestamptz,stopped_at timestamptz,UNIQUE(worker_id,external_ref)
);
CREATE TABLE compute.worker_model_cache (
 instance_id uuid REFERENCES compute.worker_instances(id),model_version_id uuid REFERENCES catalog.model_versions(id),verified_at timestamptz NOT NULL,
 PRIMARY KEY(instance_id,model_version_id)
);
CREATE TABLE compute.provider_rate_versions (
 id uuid PRIMARY KEY,provider_id uuid NOT NULL REFERENCES compute.gpu_providers(id),gpu_type_id uuid REFERENCES compute.gpu_types(id),
 currency char(3) NOT NULL,rate_minor bigint NOT NULL CHECK(rate_minor>=0),rate_unit text NOT NULL,effective_at timestamptz NOT NULL
);
CREATE TABLE compute.infrastructure_budgets (
 id uuid PRIMARY KEY,scope text NOT NULL,window_start timestamptz NOT NULL,window_end timestamptz NOT NULL,
 currency char(3) NOT NULL,limit_minor bigint NOT NULL CHECK(limit_minor>=0),spent_minor bigint NOT NULL DEFAULT 0 CHECK(spent_minor>=0),
 committed_minor bigint NOT NULL DEFAULT 0 CHECK(committed_minor>=0),UNIQUE(scope,window_start,window_end,currency),CHECK(window_end>window_start)
);
CREATE TABLE compute.spending_reservations (
 id uuid PRIMARY KEY,budget_id uuid NOT NULL REFERENCES compute.infrastructure_budgets(id),instance_id uuid REFERENCES compute.worker_instances(id),
 amount_minor bigint NOT NULL CHECK(amount_minor>=0),status text NOT NULL CHECK(status IN ('ACTIVE','SETTLED','RELEASED')),expires_at timestamptz NOT NULL
);
CREATE TABLE compute.provisioning_events (
 id uuid PRIMARY KEY,instance_id uuid NOT NULL REFERENCES compute.worker_instances(id),event_type text NOT NULL,details jsonb NOT NULL,occurred_at timestamptz NOT NULL
);
CREATE TABLE compute.infrastructure_cost_entries (
 id uuid PRIMARY KEY,instance_id uuid NOT NULL REFERENCES compute.worker_instances(id),rate_version_id uuid REFERENCES compute.provider_rate_versions(id),
 amount_minor bigint NOT NULL CHECK(amount_minor>=0),currency char(3) NOT NULL,source_ref text NOT NULL UNIQUE,occurred_at timestamptz NOT NULL
);
CREATE TABLE jobs.generation_attempts (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,job_id uuid NOT NULL,instance_id uuid REFERENCES compute.worker_instances(id),
 attempt_no integer NOT NULL CHECK(attempt_no>0),status text NOT NULL CHECK(status IN ('ASSIGNED','RUNNING','SUCCEEDED','FAILED','CANCELLED','LOST')),
 stage text CHECK(stage IN ('PROVISIONING','LOADING_MODEL','INFERENCE','POST_PROCESSING','UPLOADING','MODERATING','ATTESTING_RESULT')),
 started_at timestamptz,ended_at timestamptz,UNIQUE(org_id,id),UNIQUE(job_id,attempt_no),
 FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id)
);
CREATE UNIQUE INDEX one_active_attempt ON jobs.generation_attempts(job_id) WHERE status IN ('ASSIGNED','RUNNING');
CREATE TABLE compute.worker_leases (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,attempt_id uuid NOT NULL,instance_id uuid NOT NULL REFERENCES compute.worker_instances(id),
 fence bigint NOT NULL CHECK(fence>0),expires_at timestamptz NOT NULL,released_at timestamptz,
 FOREIGN KEY(org_id,attempt_id) REFERENCES jobs.generation_attempts(org_id,id),UNIQUE(attempt_id,fence)
);
CREATE UNIQUE INDEX one_active_lease ON compute.worker_leases(attempt_id) WHERE released_at IS NULL;
CREATE TABLE jobs.job_progress_events (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,attempt_id uuid NOT NULL,sequence bigint NOT NULL CHECK(sequence>=0),
 stage text NOT NULL,progress numeric(5,2) CHECK(progress>=0 AND progress<=100),occurred_at timestamptz NOT NULL,
 UNIQUE(attempt_id,sequence),FOREIGN KEY(org_id,attempt_id) REFERENCES jobs.generation_attempts(org_id,id)
);
CREATE TABLE jobs.generation_usage (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,attempt_id uuid NOT NULL,meter_version text NOT NULL,usage jsonb NOT NULL,
 verified boolean NOT NULL DEFAULT false,created_at timestamptz NOT NULL,FOREIGN KEY(org_id,attempt_id) REFERENCES jobs.generation_attempts(org_id,id)
);
CREATE TABLE jobs.job_errors (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,job_id uuid NOT NULL,attempt_id uuid,code text NOT NULL,retryable boolean NOT NULL,
 occurred_at timestamptz NOT NULL,FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),
 FOREIGN KEY(org_id,attempt_id) REFERENCES jobs.generation_attempts(org_id,id)
);
CREATE TABLE ops.moderation_policies (id uuid PRIMARY KEY,version integer NOT NULL UNIQUE,rules jsonb NOT NULL,published_at timestamptz);
CREATE TABLE ops.moderation_checks (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),job_id uuid,asset_id uuid,policy_id uuid NOT NULL REFERENCES ops.moderation_policies(id),
 stage text NOT NULL CHECK(stage IN ('INPUT','OUTPUT')),outcome text NOT NULL CHECK(outcome IN ('ALLOWED','BLOCKED','REVIEW_REQUIRED','SYSTEM_ERROR')),evidence_ref text,
 created_at timestamptz NOT NULL,UNIQUE(org_id,id),FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
);
CREATE TABLE ops.moderation_cases (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,check_id uuid NOT NULL,status text NOT NULL CHECK(status IN ('OPEN','UNDER_REVIEW','RESOLVED')),
 outcome text,reviewer_id uuid REFERENCES iam.users(id),review_deadline timestamptz NOT NULL,UNIQUE(org_id,id),
 FOREIGN KEY(org_id,check_id) REFERENCES ops.moderation_checks(org_id,id)
);
CREATE TABLE ops.enforcement_actions (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,user_id uuid NOT NULL REFERENCES iam.users(id),case_id uuid,
 kind text NOT NULL,reason text NOT NULL,starts_at timestamptz NOT NULL,ends_at timestamptz,actor_id uuid REFERENCES iam.users(id),reversed_at timestamptz,
 UNIQUE(org_id,id),FOREIGN KEY(org_id,case_id) REFERENCES ops.moderation_cases(org_id,id)
);
CREATE TABLE ops.appeals (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,action_id uuid NOT NULL,user_id uuid NOT NULL REFERENCES iam.users(id),
 status text NOT NULL CHECK(status IN ('OPEN','UNDER_REVIEW','UPHELD','OVERTURNED')),statement text NOT NULL,reviewer_id uuid REFERENCES iam.users(id),
 created_at timestamptz NOT NULL, resolved_at timestamptz,FOREIGN KEY(org_id,action_id) REFERENCES ops.enforcement_actions(org_id,id)
);

CREATE TABLE assets.storage_transitions (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),change_id uuid,
 status text NOT NULL CHECK(status IN ('BLOCKED','GRACE','RESOLVED','CLEANUP')),
 effective_at timestamptz NOT NULL,grace_deadline timestamptz,quota_bytes bigint NOT NULL CHECK(quota_bytes>=0),
 policy_snapshot jsonb NOT NULL,FOREIGN KEY(org_id,change_id) REFERENCES commerce.subscription_changes(org_id,id)
);
CREATE TABLE commerce.credit_financial_holds (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,allocation_id uuid NOT NULL,refund_id uuid,chargeback_id uuid,
 units bigint NOT NULL CHECK(units>0),status text NOT NULL CHECK(status IN ('FROZEN','RELEASED','REVOKED')),
 FOREIGN KEY(org_id,allocation_id) REFERENCES commerce.credit_allocations(org_id,id),
 FOREIGN KEY(org_id,refund_id) REFERENCES commerce.refunds(org_id,id),
 FOREIGN KEY(org_id,chargeback_id) REFERENCES commerce.chargebacks(org_id,id),
 CHECK((refund_id IS NOT NULL) <> (chargeback_id IS NOT NULL))
);
CREATE TABLE ops.notifications (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),user_id uuid NOT NULL REFERENCES iam.users(id),
 kind text NOT NULL,template_version text NOT NULL,scheduled_at timestamptz NOT NULL,sent_at timestamptz,source_key text NOT NULL UNIQUE
);

-- Append-only ledger, audit and original issued financial snapshots. Production also requires restricted grants,
-- transaction-level service invariants, append-only history, and migration/concurrency tests.
CREATE FUNCTION ops.reject_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'immutable record'; END;
$$;
CREATE TRIGGER immutable_credit_ledger BEFORE UPDATE OR DELETE ON commerce.credit_ledger_entries FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
CREATE TRIGGER immutable_invoice BEFORE UPDATE OR DELETE ON commerce.invoices FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
CREATE TRIGGER immutable_invoice_items BEFORE UPDATE OR DELETE ON commerce.invoice_items FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
CREATE TRIGGER immutable_credit_notes BEFORE UPDATE OR DELETE ON commerce.credit_notes FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
CREATE TRIGGER immutable_audit BEFORE UPDATE OR DELETE ON ops.audit_logs FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
COMMIT;
