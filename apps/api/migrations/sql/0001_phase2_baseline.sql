-- Axora Phase 2 approved design baseline; PostgreSQL 17 target. NOT an applied migration.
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
 refresh_token_hash text NOT NULL UNIQUE, csrf_token_hash text NOT NULL, family_expires_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL, revoked_at timestamptz, rotated_at timestamptz,
 mfa_verified_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(), CHECK(expires_at>created_at AND expires_at<=family_expires_at)
);
CREATE INDEX sessions_user_expiry_idx ON iam.sessions(user_id,expires_at);
CREATE INDEX sessions_family_idx ON iam.sessions(family_id);
CREATE UNIQUE INDEX one_live_refresh_per_family ON iam.sessions(family_id) WHERE revoked_at IS NULL AND rotated_at IS NULL;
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
 verified_at timestamptz,deactivated_at timestamptz,recovery_deadline timestamptz,recovered_at timestamptz,cleanup_started_at timestamptz,completed_at timestamptz,
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id),
 CHECK((status='REQUESTED' AND deactivated_at IS NULL AND recovery_deadline IS NULL AND recovered_at IS NULL AND completed_at IS NULL)
    OR (status<>'REQUESTED' AND verified_at IS NOT NULL AND deactivated_at IS NOT NULL AND recovery_deadline IS NOT NULL
        AND verified_at<=deactivated_at AND recovery_deadline=deactivated_at+interval '720 hours')),
 CHECK((status='RECOVERED' AND recovered_at IS NOT NULL AND recovered_at>=deactivated_at AND recovered_at<recovery_deadline)
    OR (status<>'RECOVERED' AND recovered_at IS NULL)),
 CHECK((status IN ('IRREVERSIBLE_CLEANUP','COMPLETED') AND cleanup_started_at IS NOT NULL AND cleanup_started_at>=recovery_deadline)
    OR (status NOT IN ('IRREVERSIBLE_CLEANUP','COMPLETED') AND cleanup_started_at IS NULL)),
 CHECK((status='COMPLETED' AND completed_at IS NOT NULL AND completed_at>=cleanup_started_at)
    OR (status<>'COMPLETED' AND completed_at IS NULL))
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
 display_name text NOT NULL,entitlements jsonb NOT NULL,
 allocation_frequency text NOT NULL CHECK(allocation_frequency IN ('MONTHLY','QUARTERLY','ANNUAL')),
 allocation_units bigint NOT NULL CHECK(allocation_units>=0),UNIQUE(plan_id,version),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
CREATE TABLE commerce.plan_prices (
 id uuid PRIMARY KEY,plan_version_id uuid NOT NULL REFERENCES commerce.plan_versions(id),region text NOT NULL,currency char(3) NOT NULL,
 billing_interval text NOT NULL CHECK(billing_interval IN ('MONTHLY','ANNUAL')),amount_minor bigint NOT NULL CHECK(amount_minor>=0),tax_inclusive boolean NOT NULL,
 UNIQUE(plan_version_id,id),UNIQUE(plan_version_id,region,currency,billing_interval)
);
CREATE TABLE commerce.credit_packs (id uuid PRIMARY KEY,code text NOT NULL UNIQUE,archived_at timestamptz);
CREATE TABLE commerce.credit_pack_versions (
 id uuid PRIMARY KEY,pack_id uuid NOT NULL REFERENCES commerce.credit_packs(id),version integer NOT NULL CHECK(version>0),
 credit_units bigint NOT NULL CHECK(credit_units>0),amount_minor bigint NOT NULL CHECK(amount_minor>0),
 currency char(3) NOT NULL,region text NOT NULL,UNIQUE(pack_id,version,region,currency),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
CREATE TABLE commerce.promotional_campaigns (
 id uuid PRIMARY KEY,version integer NOT NULL CHECK(version>0),code text NOT NULL,enabled boolean NOT NULL,
 rules jsonb NOT NULL, budget_units bigint CHECK(budget_units>=0),starts_at timestamptz NOT NULL,ends_at timestamptz,
 UNIQUE(code,version),CHECK(ends_at IS NULL OR ends_at>starts_at),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
CREATE TABLE commerce.promotion_grants (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),user_id uuid NOT NULL REFERENCES iam.users(id),
 campaign_id uuid NOT NULL REFERENCES commerce.promotional_campaigns(id),eligibility_key text NOT NULL,units bigint NOT NULL CHECK(units>0),
 granted_at timestamptz NOT NULL, UNIQUE(org_id,id), UNIQUE(campaign_id,eligibility_key),
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id)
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
 FOREIGN KEY(org_id,subscription_id) REFERENCES commerce.subscriptions(org_id,id),CHECK(ends_at>starts_at),
 FOREIGN KEY(plan_version_id,price_id) REFERENCES commerce.plan_prices(plan_version_id,id)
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
 snapshot jsonb NOT NULL,expires_at timestamptz NOT NULL,fulfilled_at timestamptz,UNIQUE(org_id,id),UNIQUE(org_id,id,amount_minor,currency),
 FOREIGN KEY(org_id,billing_account_id) REFERENCES commerce.billing_accounts(org_id,id)
);
CREATE TABLE commerce.payment_attempts (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,order_id uuid NOT NULL,provider_id uuid NOT NULL REFERENCES commerce.payment_providers(id),
 provider_ref text,status text NOT NULL CHECK(status IN ('CREATED','PENDING','SUCCEEDED','FAILED','EXPIRED')),
 created_at timestamptz NOT NULL DEFAULT now(),UNIQUE(org_id,id),UNIQUE(org_id,order_id,provider_id,id),UNIQUE(provider_id,provider_ref),
 FOREIGN KEY(org_id,order_id) REFERENCES commerce.purchase_orders(org_id,id)
);
CREATE TABLE commerce.payment_transactions (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,order_id uuid NOT NULL,attempt_id uuid NOT NULL,provider_id uuid NOT NULL REFERENCES commerce.payment_providers(id),
 provider_transaction_ref text NOT NULL,amount_minor bigint NOT NULL CHECK(amount_minor>=0),currency char(3) NOT NULL,
 verified_at timestamptz NOT NULL,UNIQUE(org_id,id),UNIQUE(org_id,order_id,id,amount_minor,currency),UNIQUE(provider_id,provider_transaction_ref),
 FOREIGN KEY(org_id,order_id,provider_id,attempt_id) REFERENCES commerce.payment_attempts(org_id,order_id,provider_id,id)
);
CREATE TABLE commerce.payment_events (
 provider_id uuid REFERENCES commerce.payment_providers(id),provider_event_id text NOT NULL, verified_at timestamptz NOT NULL,
 event_type text NOT NULL,payload_hash text NOT NULL,processed_at timestamptz,PRIMARY KEY(provider_id,provider_event_id)
);
CREATE TABLE commerce.order_fulfillments (
 org_id uuid NOT NULL,order_id uuid PRIMARY KEY,payment_id uuid NOT NULL UNIQUE,fulfilled_at timestamptz NOT NULL,amount_minor bigint NOT NULL CHECK(amount_minor>=0),currency char(3) NOT NULL,
 FOREIGN KEY(org_id,order_id,amount_minor,currency) REFERENCES commerce.purchase_orders(org_id,id,amount_minor,currency),
 FOREIGN KEY(org_id,order_id,payment_id,amount_minor,currency) REFERENCES commerce.payment_transactions(org_id,order_id,id,amount_minor,currency)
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
 id uuid PRIMARY KEY,jurisdiction text NOT NULL,version integer NOT NULL CHECK(version>0),rules jsonb NOT NULL,
 UNIQUE(jurisdiction,version),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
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
 UNIQUE(org_id,id),UNIQUE(org_id,id,original_kind,funding_class),UNIQUE(org_id,id,source_allocation_id),UNIQUE(org_id,source_key),FOREIGN KEY(org_id,wallet_id) REFERENCES commerce.credit_wallets(org_id,id),
 FOREIGN KEY(org_id,payment_id) REFERENCES commerce.payment_transactions(org_id,id),
 FOREIGN KEY(org_id,cycle_id) REFERENCES commerce.allocation_cycles(org_id,id),
 FOREIGN KEY(org_id,promo_grant_id) REFERENCES commerce.promotion_grants(org_id,id),
 FOREIGN KEY(org_id,source_allocation_id,original_kind,funding_class) REFERENCES commerce.credit_allocations(org_id,id,original_kind,funding_class),
 CHECK((kind=original_kind AND source_allocation_id IS NULL) OR (kind='COMPENSATION' AND source_allocation_id IS NOT NULL AND source_allocation_id<>id)),
 CHECK(expires_at IS NULL OR expires_at>issued_at),
 CHECK((funding_class='PAID' AND original_kind IN ('SUBSCRIPTION','PURCHASED')) OR (funding_class='PROMOTIONAL' AND original_kind IN ('FREE','PROMOTIONAL'))),
 CHECK((original_kind='PURCHASED' AND expires_at IS NULL) OR (original_kind<>'PURCHASED' AND expires_at IS NOT NULL))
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
 FOREIGN KEY(org_id,new_allocation_id,source_allocation_id) REFERENCES commerce.credit_allocations(org_id,id,source_allocation_id)
);

CREATE TABLE catalog.ai_models (id uuid PRIMARY KEY,code text NOT NULL UNIQUE,name text NOT NULL,enabled boolean NOT NULL DEFAULT false);
CREATE TABLE catalog.model_versions (
 id uuid PRIMARY KEY,model_id uuid NOT NULL REFERENCES catalog.ai_models(id),version text NOT NULL,config_version integer NOT NULL CHECK(config_version>0),display_name text NOT NULL,capabilities jsonb NOT NULL,
 parameter_schema jsonb NOT NULL,enabled boolean NOT NULL DEFAULT false,UNIQUE(model_id,config_version),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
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
 rules jsonb NOT NULL,UNIQUE(rule_id,version),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
CREATE TABLE assets.retention_policies (
 id uuid PRIMARY KEY,code text NOT NULL,version integer NOT NULL CHECK(version>0),rules jsonb NOT NULL,UNIQUE(code,version),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
CREATE TABLE assets.storage_usage (
 org_id uuid PRIMARY KEY REFERENCES iam.organizations(id),used_bytes bigint NOT NULL CHECK(used_bytes>=0),reserved_bytes bigint NOT NULL CHECK(reserved_bytes>=0),
 quota_bytes bigint NOT NULL CHECK(quota_bytes>=0),revision bigint NOT NULL DEFAULT 0
);
CREATE TABLE assets.projects (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),name text NOT NULL,created_by uuid NOT NULL REFERENCES iam.users(id),
 created_at timestamptz NOT NULL DEFAULT now(),deleted_at timestamptz,UNIQUE(org_id,id),
 FOREIGN KEY(org_id,created_by) REFERENCES iam.organization_members(org_id,user_id)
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
 status text NOT NULL,expires_at timestamptz NOT NULL,completed_at timestamptz,UNIQUE(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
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
 created_by uuid NOT NULL REFERENCES iam.users(id),UNIQUE(org_id,id),
 FOREIGN KEY(org_id,created_by) REFERENCES iam.organization_members(org_id,user_id)
);

CREATE TABLE jobs.generation_quotes (
 id uuid PRIMARY KEY,org_id uuid NOT NULL REFERENCES iam.organizations(id),requester_id uuid NOT NULL REFERENCES iam.users(id),
 model_version_id uuid NOT NULL REFERENCES catalog.model_versions(id),workflow_id uuid NOT NULL,pricing_version_id uuid NOT NULL REFERENCES catalog.pricing_rule_versions(id),
 funding_class text NOT NULL CHECK(funding_class IN ('PAID','PROMOTIONAL')),generation_type text NOT NULL CHECK(generation_type IN ('TEXT_TO_IMAGE','IMAGE_TO_IMAGE','IMAGE_UPSCALE','TEXT_TO_VIDEO','IMAGE_TO_VIDEO','VIDEO_TO_VIDEO')),
 output_count integer NOT NULL CHECK(output_count>0),max_units bigint NOT NULL CHECK(max_units>0),spec jsonb NOT NULL,
 entitlement_snapshot jsonb NOT NULL,retention_snapshot jsonb NOT NULL,estimated_storage_bytes bigint NOT NULL CHECK(estimated_storage_bytes>=0),
 independent_outputs boolean NOT NULL DEFAULT false,expires_at timestamptz NOT NULL,created_at timestamptz NOT NULL,UNIQUE(org_id,id),
 FOREIGN KEY(model_version_id,workflow_id) REFERENCES catalog.model_workflows(model_version_id,id),
 CHECK(funding_class<>'PROMOTIONAL' OR output_count=1),CHECK(expires_at>created_at),
 FOREIGN KEY(org_id,requester_id) REFERENCES iam.organization_members(org_id,user_id)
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
 UNIQUE(job_id,output_no),UNIQUE(org_id,job_id,output_no),UNIQUE(org_id,id),FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id),FOREIGN KEY(org_id,asset_id) REFERENCES assets.media_assets(org_id,id)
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
CREATE TABLE compute.gpu_provider_versions (
 id uuid PRIMARY KEY,provider_id uuid NOT NULL REFERENCES compute.gpu_providers(id),version integer NOT NULL CHECK(version>0),
 enabled boolean NOT NULL,regions jsonb NOT NULL CHECK(jsonb_typeof(regions)='array'),UNIQUE(provider_id,version),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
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
CREATE TABLE compute.gpu_budget_policy_versions (
 id uuid PRIMARY KEY,scope text NOT NULL,currency char(3) NOT NULL,version integer NOT NULL CHECK(version>0),
 hourly_minor bigint NOT NULL CHECK(hourly_minor>=0),daily_minor bigint NOT NULL CHECK(daily_minor>=0),monthly_minor bigint NOT NULL CHECK(monthly_minor>=0),
 max_workers integer NOT NULL CHECK(max_workers>=0),provisioning_enabled boolean NOT NULL,
 UNIQUE(scope,currency,version),UNIQUE(scope,currency,id),
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
CREATE TABLE compute.infrastructure_budgets (
 id uuid PRIMARY KEY,scope text NOT NULL,window_start timestamptz NOT NULL,window_end timestamptz NOT NULL,
 currency char(3) NOT NULL,policy_version_id uuid NOT NULL,limit_minor bigint NOT NULL CHECK(limit_minor>=0),spent_minor bigint NOT NULL DEFAULT 0 CHECK(spent_minor>=0),
 committed_minor bigint NOT NULL DEFAULT 0 CHECK(committed_minor>=0),UNIQUE(scope,window_start,window_end,currency),UNIQUE(scope,currency,id),CHECK(window_end>window_start),
 FOREIGN KEY(scope,currency,policy_version_id) REFERENCES compute.gpu_budget_policy_versions(scope,currency,id)
);
CREATE TABLE compute.spending_reservations (
 id uuid PRIMARY KEY,budget_id uuid NOT NULL,scope text NOT NULL,currency char(3) NOT NULL,instance_id uuid REFERENCES compute.worker_instances(id),
 policy_version_id uuid NOT NULL,amount_minor bigint NOT NULL CHECK(amount_minor>=0),status text NOT NULL CHECK(status IN ('ACTIVE','SETTLED','RELEASED')),expires_at timestamptz NOT NULL,
 FOREIGN KEY(scope,currency,budget_id) REFERENCES compute.infrastructure_budgets(scope,currency,id),
 FOREIGN KEY(scope,currency,policy_version_id) REFERENCES compute.gpu_budget_policy_versions(scope,currency,id)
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
 started_at timestamptz,ended_at timestamptz,UNIQUE(org_id,id),UNIQUE(org_id,job_id,id),UNIQUE(job_id,attempt_no),
 FOREIGN KEY(org_id,job_id) REFERENCES jobs.generation_jobs(org_id,id)
);
CREATE UNIQUE INDEX one_active_attempt ON jobs.generation_attempts(job_id) WHERE status IN ('ASSIGNED','RUNNING');
CREATE TABLE jobs.attempt_outputs (
 org_id uuid NOT NULL,job_id uuid NOT NULL,attempt_id uuid NOT NULL,output_no integer NOT NULL,
 status text NOT NULL DEFAULT 'ASSIGNED' CHECK(status IN ('ASSIGNED','SUCCEEDED','FAILED','CANCELLED','LOST')),
 upload_id uuid UNIQUE, error_code text, usage jsonb NOT NULL DEFAULT '{}', reported_at timestamptz,
 PRIMARY KEY(attempt_id,output_no),
 FOREIGN KEY(org_id,job_id,attempt_id) REFERENCES jobs.generation_attempts(org_id,job_id,id),
 FOREIGN KEY(org_id,job_id,output_no) REFERENCES jobs.job_outputs(org_id,job_id,output_no),
 FOREIGN KEY(org_id,upload_id) REFERENCES assets.upload_sessions(org_id,id),
 CHECK((status='SUCCEEDED' AND upload_id IS NOT NULL AND error_code IS NULL)
       OR status<>'SUCCEEDED'),
 CHECK(status<>'FAILED' OR error_code IS NOT NULL),
 CHECK((status='ASSIGNED')=(reported_at IS NULL))
);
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
CREATE TABLE ops.moderation_policies (
 id uuid PRIMARY KEY,version integer NOT NULL UNIQUE CHECK(version>0),rules jsonb NOT NULL,
 status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','PUBLISHED','ARCHIVED')),
 effective_at timestamptz,published_at timestamptz,
 CHECK((status='DRAFT' AND effective_at IS NULL AND published_at IS NULL)
       OR (status IN ('PUBLISHED','ARCHIVED') AND effective_at IS NOT NULL AND published_at IS NOT NULL AND effective_at>=published_at))
);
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
 UNIQUE(org_id,id),FOREIGN KEY(org_id,case_id) REFERENCES ops.moderation_cases(org_id,id),
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id)
);
CREATE TABLE ops.appeals (
 id uuid PRIMARY KEY,org_id uuid NOT NULL,action_id uuid NOT NULL,user_id uuid NOT NULL REFERENCES iam.users(id),
 status text NOT NULL CHECK(status IN ('OPEN','UNDER_REVIEW','UPHELD','OVERTURNED')),statement text NOT NULL,reviewer_id uuid REFERENCES iam.users(id),
 created_at timestamptz NOT NULL, resolved_at timestamptz,FOREIGN KEY(org_id,action_id) REFERENCES ops.enforcement_actions(org_id,id),
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id)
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
 kind text NOT NULL,template_version text NOT NULL,scheduled_at timestamptz NOT NULL,sent_at timestamptz,source_key text NOT NULL UNIQUE,
 FOREIGN KEY(org_id,user_id) REFERENCES iam.organization_members(org_id,user_id)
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
-- Published definitions are append-only. DRAFT -> PUBLISHED -> ARCHIVED; historical versions remain.
CREATE FUNCTION ops.guard_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
   IF NEW.status<>'DRAFT' THEN RAISE EXCEPTION 'version must start as draft'; END IF;
   RETURN NEW;
 END IF;
 IF TG_OP='DELETE' THEN
   IF OLD.status<>'DRAFT' THEN RAISE EXCEPTION 'published version cannot be deleted'; END IF;
   RETURN OLD;
 END IF;
 IF OLD.status='DRAFT' THEN
   IF NEW.status NOT IN ('DRAFT','PUBLISHED') THEN RAISE EXCEPTION 'invalid version transition'; END IF;
   RETURN NEW;
 END IF;
 IF OLD.status='PUBLISHED' AND NEW.status='ARCHIVED'
    AND (to_jsonb(OLD)-'status')=(to_jsonb(NEW)-'status') THEN RETURN NEW; END IF;
 RAISE EXCEPTION 'published version immutable';
END;
$$;
CREATE FUNCTION ops.guard_version_child() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_id uuid; old_parent_id uuid; version_status text;
BEGIN
 IF TG_OP<>'INSERT' THEN old_parent_id:=(to_jsonb(OLD)->>TG_ARGV[1])::uuid; END IF;
 IF TG_OP<>'DELETE' THEN parent_id:=(to_jsonb(NEW)->>TG_ARGV[1])::uuid; END IF;
 IF TG_OP='UPDATE' AND old_parent_id IS DISTINCT FROM parent_id THEN RAISE EXCEPTION 'version child cannot be reparented'; END IF;
 EXECUTE format('SELECT status FROM %s WHERE id=$1 FOR SHARE',TG_ARGV[0]) INTO version_status USING COALESCE(parent_id,old_parent_id);
 IF version_status IS DISTINCT FROM 'DRAFT' THEN RAISE EXCEPTION 'published version child immutable'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON commerce.plan_versions FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON commerce.credit_pack_versions FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON commerce.promotional_campaigns FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON commerce.tax_rules FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON catalog.model_versions FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON catalog.pricing_rule_versions FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON assets.retention_policies FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON compute.gpu_provider_versions FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON compute.gpu_budget_policy_versions FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_published_version BEFORE INSERT OR UPDATE OR DELETE ON ops.moderation_policies FOR EACH ROW EXECUTE FUNCTION ops.guard_version();
CREATE TRIGGER guard_version_child BEFORE INSERT OR UPDATE OR DELETE ON commerce.plan_prices FOR EACH ROW EXECUTE FUNCTION ops.guard_version_child('commerce.plan_versions','plan_version_id');
CREATE TRIGGER guard_version_child BEFORE INSERT OR UPDATE OR DELETE ON catalog.model_artifacts FOR EACH ROW EXECUTE FUNCTION ops.guard_version_child('catalog.model_versions','model_version_id');
CREATE TRIGGER guard_version_child BEFORE INSERT OR UPDATE OR DELETE ON catalog.model_workflows FOR EACH ROW EXECUTE FUNCTION ops.guard_version_child('catalog.model_versions','model_version_id');
CREATE TRIGGER guard_version_child BEFORE INSERT OR UPDATE OR DELETE ON catalog.model_resource_profiles FOR EACH ROW EXECUTE FUNCTION ops.guard_version_child('catalog.model_versions','model_version_id');

CREATE FUNCTION compute.guard_provider_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.id<>OLD.id OR NEW.code<>OLD.code OR NEW.kind<>OLD.kind THEN RAISE EXCEPTION 'provider identity immutable'; END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER immutable_provider_identity BEFORE UPDATE ON compute.gpu_providers FOR EACH ROW EXECUTE FUNCTION compute.guard_provider_identity();
CREATE FUNCTION jobs.guard_attempt_output() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'attempt output history immutable'; END IF;
 IF OLD.status<>'ASSIGNED' OR (NEW.org_id,NEW.job_id,NEW.attempt_id,NEW.output_no) IS DISTINCT FROM (OLD.org_id,OLD.job_id,OLD.attempt_id,OLD.output_no)
    OR (OLD.upload_id IS NOT NULL AND NEW.upload_id IS DISTINCT FROM OLD.upload_id)
 THEN RAISE EXCEPTION 'attempt output identity/result immutable'; END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER immutable_attempt_output BEFORE UPDATE OR DELETE ON jobs.attempt_outputs FOR EACH ROW EXECUTE FUNCTION jobs.guard_attempt_output();
-- A lawful purge/anonymization path, if required, uses a separately controlled migration/retention role, not the app writer.
CREATE TRIGGER immutable_allocation_provenance BEFORE UPDATE OR DELETE ON commerce.credit_allocations FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
CREATE TRIGGER immutable_verified_payment BEFORE UPDATE OR DELETE ON commerce.payment_transactions FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
CREATE TRIGGER immutable_fulfillment BEFORE UPDATE OR DELETE ON commerce.order_fulfillments FOR EACH ROW EXECUTE FUNCTION ops.reject_mutation();
COMMIT;
