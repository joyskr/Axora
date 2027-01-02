-- Operator-run after registration grants. Separate NOLOGIN group, no live credentials.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_session_runtime') THEN
        CREATE ROLE axora_session_runtime NOLOGIN NOSUPERUSER NOCREATEDB
            NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
    IF EXISTS (SELECT FROM pg_roles WHERE rolname='axora_session_runtime'
        AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
        OR EXISTS (SELECT FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
                   WHERE r.rolname='axora_session_runtime') THEN
        RAISE EXCEPTION 'Unsafe session runtime role configuration';
    END IF;
END $$;
GRANT USAGE ON SCHEMA iam,ops TO axora_session_runtime;
GRANT SELECT (id,email_normalized,password_hash,display_name,email_verified_at,status),
      UPDATE (password_hash) ON iam.users TO axora_session_runtime;
GRANT SELECT (id,owner_user_id,kind,name,status) ON iam.organizations TO axora_session_runtime;
GRANT SELECT (org_id,user_id,role,active) ON iam.organization_members TO axora_session_runtime;
GRANT SELECT (id,user_id,kind,secret_ref,verified_at,revoked_at),
      INSERT (id,user_id,kind,secret_ref), UPDATE (verified_at,revoked_at) ON iam.mfa_factors TO axora_session_runtime;
GRANT SELECT (user_id,role_code) ON iam.user_roles TO axora_session_runtime;
GRANT SELECT (id,user_id,family_id,refresh_token_hash,csrf_token_hash,family_expires_at,
       expires_at,created_at,revoked_at,rotated_at,mfa_verified_at),
      INSERT (id,user_id,family_id,refresh_token_hash,csrf_token_hash,family_expires_at,
       expires_at,created_at,mfa_verified_at), UPDATE (rotated_at,revoked_at)
    ON iam.sessions TO axora_session_runtime;
GRANT INSERT (id,actor_user_id,action,target_type,target_id,request_id)
    ON ops.audit_logs TO axora_session_runtime;
GRANT SELECT (id,user_id,purpose,secret_hash,expires_at,consumed_at,created_at),
      INSERT (id,user_id,purpose,secret_hash,expires_at,consumed_at,created_at), UPDATE (consumed_at)
    ON iam.auth_challenges TO axora_session_runtime;
COMMIT;
