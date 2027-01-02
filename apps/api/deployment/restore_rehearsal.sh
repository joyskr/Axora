#!/bin/sh
# Disposable Compose DB only. Never run against a production DSN.
set -eu
cd "$(dirname "$0")/.."
psql_local() {
    docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U axora_local_admin "$@"
}
# Unique synthetic record, never copy customer data into this rehearsal.
psql_local -d axora_local <<'SQL'
INSERT INTO iam.users(id,email_normalized,status)
VALUES ('01950000-0000-7000-8000-000000000001','restore-test@example.invalid','ACTIVE')
ON CONFLICT (id) DO NOTHING;
SQL
docker compose exec -T db pg_dump -U axora_local_admin -d axora_local \
    --format=custom --no-owner --no-privileges -f /tmp/axora-rehearsal.dump
# No drop/overwrite: an existing target aborts the rehearsal.
docker compose exec -T db createdb -U axora_local_admin axora_restore_test
docker compose exec -T db pg_restore -U axora_local_admin -d axora_restore_test \
    --no-owner --no-privileges --exit-on-error /tmp/axora-rehearsal.dump
# While isolated, reapply runtime ACLs and SECURITY DEFINER ownership. Never serve
# restored DB until privileges, data, object storage and reconciliation are validated.
for file in workspace_runtime_grants.sql media_read_runtime_grants.sql api_runtime_grants.sql registration_runtime_grants.sql session_runtime_grants.sql rbac_runtime_grants.sql; do
    psql_local -d axora_restore_test < "deployment/$file"
done
psql_local -d axora_restore_test <<'SQL'
DO $$
BEGIN
  IF (SELECT version_num FROM public.alembic_version) <> '0004_d105_referrals'
     OR (SELECT count(*) FROM information_schema.tables
         WHERE table_schema IN ('iam','commerce','catalog','assets','jobs','compute','ops','learning')
           AND table_type='BASE TABLE') <> 113
     OR NOT EXISTS (SELECT 1 FROM iam.users
                    WHERE id='01950000-0000-7000-8000-000000000001'
                      AND email_normalized='restore-test@example.invalid')
  THEN RAISE EXCEPTION 'Restore verification failed'; END IF;
  IF has_column_privilege('axora_api_runtime','iam.users','password_hash','SELECT')
     OR has_column_privilege('axora_api_runtime','assets.media_assets','status','UPDATE')
     OR has_table_privilege('axora_api_runtime','commerce.credit_ledger_entries','INSERT')
     OR (SELECT pg_get_userbyid(proowner) FROM pg_proc
         WHERE oid='assets.runtime_lock_media(uuid,uuid,uuid)'::regprocedure)
          <> 'axora_lock_executor'
  THEN RAISE EXCEPTION 'Restore privilege verification failed'; END IF;
END $$;
SET ROLE axora_api_runtime;
SELECT id,status FROM iam.users WHERE id='01950000-0000-7000-8000-000000000001';
RESET ROLE;
SQL
docker compose exec -T db rm -f /tmp/axora-rehearsal.dump
echo "Isolated restore verified: 113 tables, revision, synthetic row and restricted API role."
