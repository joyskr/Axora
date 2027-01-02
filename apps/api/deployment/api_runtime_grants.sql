-- Operator-run after workspace_runtime_grants.sql and media_read_runtime_grants.sql.
-- No login or credentials. Execute using trusted DB administration credentials.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_api_runtime') THEN
        CREATE ROLE axora_api_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS INHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_lock_executor') THEN
        CREATE ROLE axora_lock_executor NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
    IF EXISTS (
        SELECT FROM pg_roles WHERE rolname IN ('axora_api_runtime','axora_lock_executor')
        AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
        SELECT FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
        JOIN pg_roles parent ON parent.oid=m.roleid
        WHERE r.rolname IN ('axora_api_runtime','axora_lock_executor')
          AND NOT (r.rolname='axora_api_runtime'
            AND parent.rolname IN ('axora_workspace_runtime','axora_media_read_runtime'))
    ) OR EXISTS (
        SELECT FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.roleid
        WHERE r.rolname='axora_lock_executor'
    ) THEN
        RAISE EXCEPTION 'Unsafe API runtime role configuration';
    END IF;
END $$;
GRANT axora_workspace_runtime,axora_media_read_runtime TO axora_api_runtime;
GRANT USAGE ON SCHEMA catalog,commerce,jobs TO axora_api_runtime;
GRANT SELECT (asset_id) ON assets.project_assets TO axora_api_runtime;
GRANT INSERT (org_id,project_id,asset_id) ON assets.project_assets TO axora_api_runtime;
GRANT INSERT (org_id,user_id,asset_id), DELETE ON assets.media_favorites TO axora_api_runtime;
GRANT INSERT (org_id,asset_id,saved_at), DELETE ON assets.library_assets TO axora_api_runtime;
GRANT SELECT (id,org_id,created_by,name,settings),
      INSERT (id,org_id,created_by,name,settings), UPDATE (name,settings), DELETE
      ON assets.prompt_presets TO axora_api_runtime;
GRANT SELECT (id,org_id,status,auto_renew) ON commerce.subscriptions TO axora_api_runtime;
GRANT SELECT (id,org_id,subscription_id,starts_at,ends_at,entitlement_snapshot,plan_version_id)
    ON commerce.subscription_periods TO axora_api_runtime;
GRANT SELECT (id,org_id,subscription_id,kind,status,effective_at,target_plan_version_id,quote_snapshot)
    ON commerce.subscription_changes TO axora_api_runtime;
GRANT SELECT (id,code,archived_at) ON commerce.subscription_plans TO axora_api_runtime;
GRANT SELECT (id,plan_id,version,status,effective_at,allocation_units,entitlements,display_name,allocation_frequency)
    ON commerce.plan_versions TO axora_api_runtime;
GRANT SELECT (org_id,region,currency) ON commerce.billing_accounts TO axora_api_runtime;
GRANT SELECT (id,plan_version_id,region,currency,billing_interval,amount_minor)
    ON commerce.plan_prices TO axora_api_runtime;
GRANT SELECT (id,archived_at) ON commerce.credit_packs TO axora_api_runtime;
GRANT SELECT (id,pack_id,version,credit_units,amount_minor,currency,region,status,effective_at)
    ON commerce.credit_pack_versions TO axora_api_runtime;
GRANT SELECT (id,enabled) ON catalog.ai_models TO axora_api_runtime;
GRANT SELECT (id,model_id,version,config_version,display_name,capabilities,
    enabled,status,effective_at) ON catalog.model_versions TO axora_api_runtime;
GRANT SELECT (model_version_id,approval_status,verified_at,verified_by,restrictions)
    ON catalog.model_licenses TO axora_api_runtime;
GRANT SELECT (id,model_version_id,enabled) ON catalog.model_workflows TO axora_api_runtime;
GRANT SELECT (model_version_id,workflow_id) ON catalog.model_resource_profiles TO axora_api_runtime;
GRANT SELECT (id,org_id,quote_id,requester_id,status,revision,accepted_at,terminal_at,settled_units)
    ON jobs.generation_jobs TO axora_api_runtime;
GRANT SELECT (id,org_id) ON commerce.credit_wallets TO axora_api_runtime;
GRANT SELECT (id,org_id,wallet_id,kind,original_kind,funding_class,expires_at,issued_at)
    ON commerce.credit_allocations TO axora_api_runtime;
GRANT SELECT (org_id,allocation_id,available_units,reserved_units,frozen_units)
    ON commerce.credit_balances TO axora_api_runtime;
GRANT SELECT (id,org_id,allocation_id,kind,units,job_id,occurred_at)
    ON commerce.credit_ledger_entries TO axora_api_runtime;
GRANT SELECT (org_id,job_id,status,reserved_units) ON commerce.credit_reservations TO axora_api_runtime;
GRANT SELECT (id,org_id,job_id,attempt_no,status,stage) ON jobs.generation_attempts TO axora_api_runtime;
GRANT SELECT (org_id,attempt_id,stage,sequence,progress) ON jobs.job_progress_events TO axora_api_runtime;
GRANT SELECT (id,org_id,job_id,occurred_at,code) ON jobs.job_errors TO axora_api_runtime;
GRANT SELECT (org_id,job_id,output_no,status,asset_id,charge_units) ON jobs.job_outputs TO axora_api_runtime;

-- PostgreSQL row locks require UPDATE privileges. Keep those away from the API role.
-- Only these two fixed SQL functions (not arbitrary SQL/DDL) execute as a non-login
-- lock executor. They return boolean, check active ownership and hold locks until
-- caller commit/rollback. No data mutation takes place. All names are qualified.
GRANT USAGE ON SCHEMA iam,assets TO axora_lock_executor;
GRANT SELECT (id,status) ON iam.users TO axora_lock_executor;
GRANT SELECT (id,kind,status,owner_user_id) ON iam.organizations TO axora_lock_executor;
GRANT SELECT (org_id,user_id,active,role) ON iam.organization_members TO axora_lock_executor;
GRANT SELECT (id,org_id), UPDATE (created_at) ON assets.media_assets TO axora_lock_executor;
GRANT SELECT (org_id), UPDATE (revision) ON assets.storage_usage TO axora_lock_executor;
GRANT CREATE ON SCHEMA assets TO axora_lock_executor;
CREATE OR REPLACE FUNCTION assets.runtime_lock_media(p_org uuid,p_actor uuid,p_asset uuid)
RETURNS boolean LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog
AS $$
    SELECT EXISTS (SELECT 1 FROM assets.media_assets a
        WHERE a.org_id=p_org AND a.id=p_asset AND EXISTS (
            SELECT 1 FROM iam.organizations o JOIN iam.organization_members m ON m.org_id=o.id
            JOIN iam.users u ON u.id=m.user_id
            WHERE o.id=p_org AND o.owner_user_id=p_actor AND o.kind='PERSONAL'
              AND o.status='ACTIVE' AND u.id=p_actor AND u.status='ACTIVE'
              AND m.active AND m.role='OWNER'
        ) FOR UPDATE OF a)
$$;
CREATE OR REPLACE FUNCTION assets.runtime_lock_storage(p_org uuid,p_actor uuid)
RETURNS boolean LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog
AS $$
    SELECT EXISTS (SELECT 1 FROM assets.storage_usage s WHERE s.org_id=p_org AND EXISTS (
        SELECT 1 FROM iam.organizations o JOIN iam.organization_members m ON m.org_id=o.id
        JOIN iam.users u ON u.id=m.user_id
        WHERE o.id=p_org AND o.owner_user_id=p_actor AND o.kind='PERSONAL'
          AND o.status='ACTIVE' AND u.id=p_actor AND u.status='ACTIVE'
          AND m.active AND m.role='OWNER'
    ) FOR UPDATE OF s)
$$;
ALTER FUNCTION assets.runtime_lock_media(uuid,uuid,uuid) OWNER TO axora_lock_executor;
ALTER FUNCTION assets.runtime_lock_storage(uuid,uuid) OWNER TO axora_lock_executor;
REVOKE CREATE ON SCHEMA assets FROM axora_lock_executor;
REVOKE ALL ON FUNCTION assets.runtime_lock_media(uuid,uuid,uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION assets.runtime_lock_storage(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION assets.runtime_lock_media(uuid,uuid,uuid) TO axora_api_runtime;
GRANT EXECUTE ON FUNCTION assets.runtime_lock_storage(uuid,uuid) TO axora_api_runtime;
COMMIT;
