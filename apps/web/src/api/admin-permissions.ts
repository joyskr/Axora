import type { BrowserOperation } from './client'
// Exact role-to-operation mapping from frozen v1.0.0 access-matrix.yaml; no super-admin bypass.
export const adminPermissions = {
  adminUsers: 'SUPPORT_AGENT', // support.users.read
  adminAssignRole: 'SUPER_ADMIN', // security.roles.assign
  adminJobs: 'TECHNICAL_ADMIN', // technical.jobs.read
  adminCancelJob: 'TECHNICAL_ADMIN', // technical.jobs.cancel
  adminWorkers: 'TECHNICAL_ADMIN', // technical.workers.read
  adminWorkerCommand: 'TECHNICAL_ADMIN', // technical.workers.control
  adminListPlans: 'FINANCE_ADMIN', // finance.plans.read
  adminCreatePlans: 'FINANCE_ADMIN', // finance.plans.write
  adminPublishPlans: 'FINANCE_ADMIN', // finance.plans.publish
  adminListCreditPacks: 'FINANCE_ADMIN', // finance.packs.read
  adminCreateCreditPacks: 'FINANCE_ADMIN', // finance.packs.write
  adminPublishCreditPacks: 'FINANCE_ADMIN', // finance.packs.publish
  adminListPromotions: 'FINANCE_ADMIN', // finance.promotions.read
  adminCreatePromotions: 'FINANCE_ADMIN', // finance.promotions.write
  adminPublishPromotions: 'FINANCE_ADMIN', // finance.promotions.publish
  adminListPricing: 'FINANCE_ADMIN', // finance.pricing.read
  adminCreatePricing: 'FINANCE_ADMIN', // finance.pricing.write
  adminPublishPricing: 'FINANCE_ADMIN', // finance.pricing.publish
  adminListTaxRules: 'FINANCE_ADMIN', // finance.tax.read
  adminCreateTaxRules: 'FINANCE_ADMIN', // finance.tax.write
  adminPublishTaxRules: 'FINANCE_ADMIN', // finance.tax.publish
  adminListModels: 'TECHNICAL_ADMIN', // technical.models.read
  adminCreateModels: 'TECHNICAL_ADMIN', // technical.models.write
  adminPublishModels: 'TECHNICAL_ADMIN', // technical.models.publish
  adminListGpuProviders: 'TECHNICAL_ADMIN', // technical.providers.read
  adminCreateGpuProviders: 'TECHNICAL_ADMIN', // technical.providers.write
  adminPublishGpuProviders: 'TECHNICAL_ADMIN', // technical.providers.publish
  adminListGpuBudgets: 'TECHNICAL_ADMIN', // technical.budgets.read
  adminCreateGpuBudgets: 'TECHNICAL_ADMIN', // technical.budgets.write
  adminPublishGpuBudgets: 'TECHNICAL_ADMIN', // technical.budgets.publish
  adminListRetention: 'TECHNICAL_ADMIN', // technical.retention.read
  adminCreateRetention: 'TECHNICAL_ADMIN', // technical.retention.write
  adminPublishRetention: 'TECHNICAL_ADMIN', // technical.retention.publish
  adminListModerationPolicies: 'CONTENT_MODERATOR', // moderation.policies.read
  adminCreateModerationPolicies: 'CONTENT_MODERATOR', // moderation.policies.write
  adminPublishModerationPolicies: 'CONTENT_MODERATOR', // moderation.policies.publish
  adminRefunds: 'FINANCE_ADMIN', // finance.refunds.read
  adminRequestRefund: 'FINANCE_ADMIN', // finance.refunds.request
  adminReviewRefund: 'FINANCE_ADMIN', // finance.refunds.approve
  adminModerationCases: 'CONTENT_MODERATOR', // moderation.cases.read
  adminReviewCase: 'CONTENT_MODERATOR', // moderation.cases.review
  adminAppeals: 'CONTENT_MODERATOR', // moderation.appeals.read
  adminReviewAppeal: 'CONTENT_MODERATOR', // moderation.appeals.review
  adminFeatureFlag: 'TECHNICAL_ADMIN', // technical.flags.manage
  adminAnalytics: 'FINANCE_ADMIN', // finance.analytics.read
  adminAudit: 'SUPER_ADMIN', // security.audit.read
  adminChargebacks: 'FINANCE_ADMIN', // finance.chargebacks.read
  adminReconciliation: 'FINANCE_ADMIN', // finance.reconciliation.read
  adminResolveReconciliation: 'FINANCE_ADMIN', // finance.reconciliation.resolve
  adminCreditAdjustment: 'FINANCE_ADMIN', // finance.credits.adjust
  adminEnforce: 'CONTENT_MODERATOR', // moderation.enforcement.write
  adminDeletions: 'SUPPORT_AGENT', // support.deletions.read
} as const satisfies Partial<Record<BrowserOperation,string>>
export type AdminOperation=keyof typeof adminPermissions
export type AdminRole=typeof adminPermissions[AdminOperation]
export const adminRoles:AdminRole[]=['SUPPORT_AGENT','CONTENT_MODERATOR','FINANCE_ADMIN','TECHNICAL_ADMIN','SUPER_ADMIN']
