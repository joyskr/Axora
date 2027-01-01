# MVP traceability (approved v1.0.0)

Every feature ID maps to one or more API operationIds. This mapping is coverage of contract surface, not implementation evidence. Frontend-only controls use the model and quote contracts.

| Feature | Operations |
|---|---|
| IMG-01 | listModels, quoteGeneration, submitGeneration, getGeneration |
| IMG-02 | startUpload, completeUpload, quoteGeneration, submitGeneration |
| IMG-03 | getModel, quoteGeneration |
| IMG-04 | startUpload, completeUpload, quoteGeneration |
| IMG-05 | getModel, quoteGeneration |
| IMG-06 | quoteGeneration, submitGeneration, getGeneration |
| IMG-07 | getModel, quoteGeneration, submitGeneration |
| VID-01 | getModel, quoteGeneration, submitGeneration |
| VID-02 | startUpload, quoteGeneration, submitGeneration |
| VID-03 | startUpload, completeUpload, quoteGeneration, submitGeneration |
| VID-04 | getModel, quoteGeneration |
| VID-05 | getModel, quoteGeneration |
| VID-06 | getModel, quoteGeneration |
| WRK-01 | listModels, quoteGeneration |
| WRK-02 | getModel, quoteGeneration |
| WRK-03 | listProjects, createProject, getProject, renameProject, deleteProject, linkProjectAsset |
| WRK-04 | listGenerations, getGeneration |
| WRK-05 | listLibrary, saveLibrary, unsaveLibrary, getStorageUsage |
| WRK-06 | listPresets, createPreset, updatePreset, deletePreset |
| WRK-07 | listFavorites, favoriteMedia, unfavoriteMedia |
| WRK-08 | downloadMedia |
| WRK-09 | streamGeneration, getGeneration, cancelGeneration |
| ACC-01 | register, login, refresh, logout, verifyEmail, resetPassword |
| ACC-02 | listPlans, getSubscription, quoteSubscriptionChange, confirmSubscriptionChange, cancelSubscription |
| ACC-03 | listCreditPacks, createPurchaseOrder, startCheckout, paymentWebhook |
| ACC-04 | getCreditBalance, listAllocations, listCreditHistory |
| ACC-05 | quoteGeneration |
| ACC-06 | listPayments, listInvoices, downloadInvoice |
| ACC-07 | getGeneration, listCreditHistory, workerResult |
| ADM-01 | adminUsers, adminAssignRole, adminEnforce |
| ADM-02 | adminListModels, adminCreateModels, adminPublishModels |
| ADM-03 | adminWorkers, adminWorkerCommand, adminListGpuProviders, adminListGpuBudgets |
| ADM-04 | adminJobs, adminCancelJob |
| ADM-05 | adminListPricing, adminCreatePricing, adminPublishPricing, adminListCreditPacks, adminCreditAdjustment |
| ADM-06 | adminAnalytics, adminReconciliation |
| ADM-07 | adminModerationCases, adminReviewCase, adminAppeals, adminReviewAppeal |
| ADM-08 | adminFeatureFlag, adminPublishModels |

Cross-cutting privacy, data expiry, auth, billing, moderation, scheduler budgets, legal and commercial activation rules are in PRD, lifecycle doc, access matrix and schemas.

## D-101 additive v1.1.0

| Requirement | Operations / integration |
|---|---|
| Optional consent and withdrawal | getLearningConsent, setLearningConsent |
| Explicit selected/rejected/paired outputs | recordLearningFeedback |
| Explicit original/revised prompt lineage | recordLearningPromptRevision |
| Implicit selected preview/upscale lineage and actions | server-confirmed hooks on existing accepted jobs, results, media favorites/download grants/reuse; no client-written implicit signal |
| Retention, withdrawal, rights, source eligibility | learning lifecycle and scoped service checks, existing cleanup |

No change to original 37 feature IDs or API operations; D-101 is a cross-cutting requirement, not training or new generation capability.
