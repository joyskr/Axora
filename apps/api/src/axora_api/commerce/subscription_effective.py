"""Read the effective paid plan without rewriting the original paid period."""

# Shared SQL fragment. Every caller scopes the surrounding period to the tenant.
# Only the internal verified upgrade writer can mark a change APPLIED.
APPLIED_UPGRADE = """
LEFT JOIN LATERAL (
    SELECT c.id,c.target_plan_version_id,c.quote_snapshot
    FROM commerce.subscription_changes c
    WHERE c.org_id=p.org_id AND c.subscription_id=p.subscription_id
      AND c.kind='UPGRADE' AND c.status='APPLIED'
      AND c.quote_snapshot->>'period_id'=p.id::text
    ORDER BY c.effective_at DESC,c.id DESC LIMIT 1
) u ON true
"""
