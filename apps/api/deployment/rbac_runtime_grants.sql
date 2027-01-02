-- Frozen v1.0.0 access matrix. Operator-run, no user assignments.
BEGIN;
INSERT INTO iam.roles(code) VALUES ('GUEST'),('REGISTERED_USER'),('SUPPORT_AGENT'),('CONTENT_MODERATOR'),('FINANCE_ADMIN'),('TECHNICAL_ADMIN'),('SUPER_ADMIN') ON CONFLICT DO NOTHING;
INSERT INTO iam.permissions(code) VALUES ('support.users.read'),
('security.roles.assign'),
('technical.jobs.read'),
('technical.jobs.cancel'),
('technical.workers.read'),
('technical.workers.control'),
('finance.plans.read'),
('finance.plans.write'),
('finance.plans.publish'),
('finance.packs.read'),
('finance.packs.write'),
('finance.packs.publish'),
('finance.promotions.read'),
('finance.promotions.write'),
('finance.promotions.publish'),
('finance.pricing.read'),
('finance.pricing.write'),
('finance.pricing.publish'),
('finance.tax.read'),
('finance.tax.write'),
('finance.tax.publish'),
('technical.models.read'),
('technical.models.write'),
('technical.models.publish'),
('technical.providers.read'),
('technical.providers.write'),
('technical.providers.publish'),
('technical.budgets.read'),
('technical.budgets.write'),
('technical.budgets.publish'),
('technical.retention.read'),
('technical.retention.write'),
('technical.retention.publish'),
('moderation.policies.read'),
('moderation.policies.write'),
('moderation.policies.publish'),
('finance.refunds.read'),
('finance.refunds.request'),
('finance.refunds.approve'),
('moderation.cases.read'),
('moderation.cases.review'),
('moderation.appeals.read'),
('moderation.appeals.review'),
('technical.flags.manage'),
('finance.analytics.read'),
('security.audit.read'),
('finance.chargebacks.read'),
('finance.reconciliation.read'),
('finance.reconciliation.resolve'),
('finance.credits.adjust'),
('moderation.enforcement.write'),
('support.deletions.read') ON CONFLICT DO NOTHING;
INSERT INTO iam.role_permissions(role_code,permission_code) VALUES ('SUPPORT_AGENT','support.users.read'),
('SUPER_ADMIN','security.roles.assign'),
('TECHNICAL_ADMIN','technical.jobs.read'),
('TECHNICAL_ADMIN','technical.jobs.cancel'),
('TECHNICAL_ADMIN','technical.workers.read'),
('TECHNICAL_ADMIN','technical.workers.control'),
('FINANCE_ADMIN','finance.plans.read'),
('FINANCE_ADMIN','finance.plans.write'),
('FINANCE_ADMIN','finance.plans.publish'),
('FINANCE_ADMIN','finance.packs.read'),
('FINANCE_ADMIN','finance.packs.write'),
('FINANCE_ADMIN','finance.packs.publish'),
('FINANCE_ADMIN','finance.promotions.read'),
('FINANCE_ADMIN','finance.promotions.write'),
('FINANCE_ADMIN','finance.promotions.publish'),
('FINANCE_ADMIN','finance.pricing.read'),
('FINANCE_ADMIN','finance.pricing.write'),
('FINANCE_ADMIN','finance.pricing.publish'),
('FINANCE_ADMIN','finance.tax.read'),
('FINANCE_ADMIN','finance.tax.write'),
('FINANCE_ADMIN','finance.tax.publish'),
('TECHNICAL_ADMIN','technical.models.read'),
('TECHNICAL_ADMIN','technical.models.write'),
('TECHNICAL_ADMIN','technical.models.publish'),
('TECHNICAL_ADMIN','technical.providers.read'),
('TECHNICAL_ADMIN','technical.providers.write'),
('TECHNICAL_ADMIN','technical.providers.publish'),
('TECHNICAL_ADMIN','technical.budgets.read'),
('TECHNICAL_ADMIN','technical.budgets.write'),
('TECHNICAL_ADMIN','technical.budgets.publish'),
('TECHNICAL_ADMIN','technical.retention.read'),
('TECHNICAL_ADMIN','technical.retention.write'),
('TECHNICAL_ADMIN','technical.retention.publish'),
('CONTENT_MODERATOR','moderation.policies.read'),
('CONTENT_MODERATOR','moderation.policies.write'),
('CONTENT_MODERATOR','moderation.policies.publish'),
('FINANCE_ADMIN','finance.refunds.read'),
('FINANCE_ADMIN','finance.refunds.request'),
('FINANCE_ADMIN','finance.refunds.approve'),
('CONTENT_MODERATOR','moderation.cases.read'),
('CONTENT_MODERATOR','moderation.cases.review'),
('CONTENT_MODERATOR','moderation.appeals.read'),
('CONTENT_MODERATOR','moderation.appeals.review'),
('TECHNICAL_ADMIN','technical.flags.manage'),
('FINANCE_ADMIN','finance.analytics.read'),
('SUPER_ADMIN','security.audit.read'),
('FINANCE_ADMIN','finance.chargebacks.read'),
('FINANCE_ADMIN','finance.reconciliation.read'),
('FINANCE_ADMIN','finance.reconciliation.resolve'),
('FINANCE_ADMIN','finance.credits.adjust'),
('CONTENT_MODERATOR','moderation.enforcement.write'),
('SUPPORT_AGENT','support.deletions.read') ON CONFLICT DO NOTHING;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='axora_rbac_runtime') THEN
        CREATE ROLE axora_rbac_runtime NOLOGIN NOSUPERUSER NOCREATEDB
            NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
    IF EXISTS (SELECT FROM pg_roles WHERE rolname='axora_rbac_runtime'
        AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
        OR EXISTS (SELECT FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
                   WHERE r.rolname='axora_rbac_runtime') THEN
        RAISE EXCEPTION 'Unsafe RBAC runtime role configuration';
    END IF;
END $$;
GRANT USAGE ON SCHEMA iam,ops TO axora_rbac_runtime;
GRANT SELECT (id,email_normalized,status,email_verified_at,created_at) ON iam.users TO axora_rbac_runtime;
GRANT SELECT (user_id,role_code), INSERT (user_id,role_code), DELETE
    ON iam.user_roles TO axora_rbac_runtime;
GRANT SELECT (role_code,permission_code) ON iam.role_permissions TO axora_rbac_runtime;
GRANT SELECT (user_id,verified_at,revoked_at) ON iam.mfa_factors TO axora_rbac_runtime;
GRANT SELECT (id,user_id,mfa_verified_at,csrf_token_hash,revoked_at,rotated_at,expires_at,family_expires_at),
      UPDATE (revoked_at) ON iam.sessions TO axora_rbac_runtime;
GRANT SELECT (user_id,consumed_at), UPDATE (consumed_at)
    ON iam.auth_challenges TO axora_rbac_runtime;
GRANT SELECT (scope,operation,key,request_hash,expires_at,response_status),
      INSERT (scope,operation,key,request_hash,expires_at,response_status)
    ON ops.idempotency_records TO axora_rbac_runtime;
GRANT INSERT (id,actor_user_id,action,target_type,target_id,reason,request_id,metadata)
    ON ops.audit_logs TO axora_rbac_runtime;

-- Same row-lock order as identity flows; no direct user update privilege for RBAC.
GRANT USAGE, CREATE ON SCHEMA iam TO axora_lock_executor;
GRANT SELECT (id), UPDATE (id) ON iam.users TO axora_lock_executor;
CREATE OR REPLACE FUNCTION iam.runtime_lock_role_users(p_actor uuid,p_target uuid)
RETURNS boolean LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT count(*)=CASE WHEN p_actor=p_target THEN 1 ELSE 2 END FROM
      (SELECT id FROM iam.users WHERE id IN (p_actor,p_target) ORDER BY id FOR UPDATE) locked
$$;
ALTER FUNCTION iam.runtime_lock_role_users(uuid,uuid) OWNER TO axora_lock_executor;
REVOKE CREATE ON SCHEMA iam FROM axora_lock_executor;
REVOKE ALL ON FUNCTION iam.runtime_lock_role_users(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION iam.runtime_lock_role_users(uuid,uuid) TO axora_rbac_runtime;
COMMIT;
