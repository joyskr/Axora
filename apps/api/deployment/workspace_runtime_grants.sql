-- Operator-run, only after migrations; dedicated non-login privilege group.
-- No password, login account, owner membership, learning, ledger or worker access.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_workspace_runtime') THEN
        CREATE ROLE axora_workspace_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS;
    END IF;
    IF EXISTS (
        SELECT FROM pg_roles WHERE rolname='axora_workspace_runtime'
        AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
        SELECT FROM pg_auth_members WHERE member =
          (SELECT oid FROM pg_roles WHERE rolname='axora_workspace_runtime')
    ) THEN
        RAISE EXCEPTION 'Unsafe workspace runtime role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public,iam,assets,ops TO axora_workspace_runtime;
GRANT SELECT (version_num) ON public.alembic_version TO axora_workspace_runtime;
GRANT SELECT (id,status) ON iam.users TO axora_workspace_runtime;
GRANT SELECT (id,owner_user_id,kind,name,status) ON iam.organizations TO axora_workspace_runtime;
GRANT SELECT (org_id,user_id,role,active) ON iam.organization_members TO axora_workspace_runtime;
GRANT SELECT ON assets.projects TO axora_workspace_runtime;
GRANT INSERT (id,org_id,name,created_by), UPDATE (name,deleted_at)
    ON assets.projects TO axora_workspace_runtime;
GRANT SELECT (org_id,project_id), DELETE ON assets.project_assets TO axora_workspace_runtime;
GRANT SELECT ON ops.idempotency_records TO axora_workspace_runtime;
GRANT INSERT (scope,operation,key,request_hash,expires_at),
      UPDATE (resource_id,response_status,response_body)
    ON ops.idempotency_records TO axora_workspace_runtime;
GRANT INSERT (id,actor_user_id,org_id,action,target_type,target_id,request_id)
    ON ops.audit_logs TO axora_workspace_runtime;
COMMIT;
