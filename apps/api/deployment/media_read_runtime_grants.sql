-- Operator-run metadata reader privileges, after migrations. No object keys or bytes.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_media_read_runtime') THEN
        CREATE ROLE axora_media_read_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS;
    END IF;
    IF EXISTS (
        SELECT FROM pg_roles WHERE rolname='axora_media_read_runtime'
        AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
        SELECT FROM pg_auth_members WHERE member =
          (SELECT oid FROM pg_roles WHERE rolname='axora_media_read_runtime')
    ) THEN
        RAISE EXCEPTION 'Unsafe media read runtime role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public,iam,assets TO axora_media_read_runtime;
GRANT SELECT (version_num) ON public.alembic_version TO axora_media_read_runtime;
GRANT SELECT (id,status) ON iam.users TO axora_media_read_runtime;
GRANT SELECT (id,owner_user_id,kind,name,status) ON iam.organizations TO axora_media_read_runtime;
GRANT SELECT (org_id,user_id,role,active) ON iam.organization_members TO axora_media_read_runtime;
GRANT SELECT (id,org_id,kind,origin,status,expires_at,created_at,deleted_at)
    ON assets.media_assets TO axora_media_read_runtime;
GRANT SELECT (org_id,asset_id,size_bytes,deleted_at) ON assets.media_objects TO axora_media_read_runtime;
GRANT SELECT (org_id,user_id,asset_id) ON assets.media_favorites TO axora_media_read_runtime;
GRANT SELECT (org_id,asset_id) ON assets.library_assets TO axora_media_read_runtime;
GRANT SELECT (org_id,used_bytes,reserved_bytes,quota_bytes) ON assets.storage_usage TO axora_media_read_runtime;
COMMIT;
