-- Operator-run after api_runtime_grants.sql; no login or credentials provisioned.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_registration_runtime') THEN
        CREATE ROLE axora_registration_runtime NOLOGIN NOSUPERUSER NOCREATEDB
            NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
    IF EXISTS (SELECT FROM pg_roles WHERE rolname='axora_registration_runtime'
        AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
        OR EXISTS (SELECT FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
                   WHERE r.rolname='axora_registration_runtime') THEN
        RAISE EXCEPTION 'Unsafe registration runtime role configuration';
    END IF;
END $$;
GRANT USAGE ON SCHEMA iam,commerce,assets,ops TO axora_registration_runtime;
GRANT SELECT (id,email_normalized,status,email_verified_at),
      INSERT (id,email_normalized,password_hash,display_name,status), UPDATE (email_verified_at)
    ON iam.users TO axora_registration_runtime;
GRANT SELECT (id,user_id,purpose,secret_hash,expires_at,consumed_at,created_at),
      INSERT (id,user_id,purpose,secret_hash,expires_at,created_at), UPDATE (consumed_at)
    ON iam.auth_challenges TO axora_registration_runtime;
GRANT INSERT (id,owner_user_id,kind,name,status) ON iam.organizations TO axora_registration_runtime;
GRANT INSERT (org_id,user_id,role) ON iam.organization_members TO axora_registration_runtime;
GRANT INSERT (id,org_id,region,currency) ON commerce.billing_accounts TO axora_registration_runtime;
GRANT INSERT (id,org_id) ON commerce.credit_wallets TO axora_registration_runtime;
GRANT INSERT (org_id,used_bytes,reserved_bytes,quota_bytes)
    ON assets.storage_usage TO axora_registration_runtime;
GRANT INSERT (user_id,theme,locale) ON iam.user_preferences TO axora_registration_runtime;
GRANT INSERT (id,actor_user_id,org_id,action,target_type,target_id,request_id,metadata)
    ON ops.audit_logs TO axora_registration_runtime;

-- Keep catalog row locks behind a fixed function. Registration gets no catalog
-- mutation grant; the existing non-login lock executor cannot be assumed by it.
GRANT USAGE, CREATE ON SCHEMA commerce TO axora_lock_executor;
GRANT SELECT (id,code,archived_at), UPDATE (id)
    ON commerce.subscription_plans TO axora_lock_executor;
GRANT SELECT (id,plan_id,version,entitlements,allocation_units,status,effective_at), UPDATE (id)
    ON commerce.plan_versions TO axora_lock_executor;
CREATE OR REPLACE FUNCTION commerce.registration_free_plan()
RETURNS TABLE(id uuid, entitlements jsonb, allocation_units bigint)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT v.id,v.entitlements,v.allocation_units
    FROM commerce.subscription_plans p
    JOIN commerce.plan_versions v ON v.plan_id=p.id
    WHERE p.code='FREE' AND p.archived_at IS NULL
      AND v.status='PUBLISHED' AND v.effective_at<=CURRENT_TIMESTAMP
    ORDER BY v.effective_at DESC,v.version DESC
    LIMIT 1 FOR SHARE OF p,v
$$;
ALTER FUNCTION commerce.registration_free_plan() OWNER TO axora_lock_executor;
REVOKE CREATE ON SCHEMA commerce FROM axora_lock_executor;
REVOKE ALL ON FUNCTION commerce.registration_free_plan() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION commerce.registration_free_plan() TO axora_registration_runtime;
COMMIT;
