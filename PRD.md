# AXORA
## Product Requirements Document (PRD)

**Company:** Riaxel (Placeholder)  
**Product:** Axora AI Studio (Placeholder)  
**Version:** 1.8  
**Date:** 2 January 2027  
**Phase:** Phase 0 baseline + Phase 2 policy amendments + D-101 learning extension + D-102 launch strategy + D-103 multilingual prompt assistance + D-104 registration + D-105 launch incentives  
**Status:** PRD v1.0 approved 29 December 2026; D-083 and revised D-086 amendments approved 30 December 2026; v1.3 consolidates Phase 2 policies and received consolidated owner approval 30 December 2026  
**D-101 amendment:** Owner authorized 2027-01-01; optional consent-based preference architecture, no training or live collection yet.  
**D-102 amendment:** Owner approved 2027-01-01; API-first commercial launch, progressive hybrid infrastructure.  
**D-103 amendment:** Owner approved MVP multilingual prompt assistance and additive contract on 2027-01-01; runtime activation deferred.  
**D-104 amendment:** Owner approved verification-first signup and additive API v1.3.0 on 2027-01-01; public implementation pending.  
**Initial Market:** India  
**Long-term Market:** International  
**Repository:** joyskr/Axora  
**Classification:** Product and Engineering

---

## 1. Executive Summary

Axora is a commercial AI-powered creative platform designed to enable individuals, creators, freelancers, businesses and agencies to generate professional-quality visual content through artificial intelligence.

The platform will initially focus on image and video generation, with a scalable architecture capable of supporting future audio generation, creative editing, workflow automation and developer APIs.

Axora will operate through a hybrid commercial model combining subscriptions, independently purchased credits and controlled promotional credits.

The platform will be designed to operate without dependency on a single AI model, inference engine, GPU provider, payment provider or infrastructure vendor.

Initial software development will proceed independently of actual GPU availability through simulated workers, mock inference and controlled testing environments.

Actual commercial generation capabilities will be enabled only after technical benchmarking, commercial licensing verification, infrastructure validation and profitability assessment. D-102 makes hosted inference APIs the initial commercial execution route; rented or owned GPU availability is not a launch prerequisite. Preserve provider-neutral GPU orchestration for later hybrid execution.

## 2. Product Vision

Build an accessible, commercially sustainable and internationally scalable AI creative ecosystem that provides both simplified creative experiences and advanced generation controls.

### 2.1 Product objectives

- Enable high-quality AI image and video generation.
- Provide affordable and transparent generation pricing.
- Support beginner and professional creative workflows.
- Minimize unnecessary infrastructure expenditure.
- Maintain flexibility across AI models and GPU providers.
- Protect customer data and intellectual property.
- Build a sustainable subscription and credit-based business.
- Support future migration to company-owned infrastructure.
- Enable international expansion without fundamental architectural redesign.

### 2.2 Product positioning

Axora will pursue a balanced positioning between affordability, generation quality, creative flexibility, ease of use and commercial sustainability.

Axora will not guarantee market-leading quality, lowest pricing or unlimited generation without validated supporting evidence.

## 3. Target Audience

### 3.1 Primary B2C audience

- Individual content creators
- Social media creators
- Freelancers
- Designers
- AI enthusiasts
- Independent filmmakers
- Digital artists

### 3.2 Primary B2B audience

- Small and medium-sized businesses
- Marketing professionals
- Creative agencies
- Advertising agencies
- E-commerce businesses
- Brand management teams

### 3.3 Future audience

- Enterprise customers
- Professional production studios
- Developers and API customers
- Collaborative creative teams
- Educational institutions

Enterprise-specific functionality is outside the initial MVP.

## 4. Competitive Landscape

Reference competitors and ecosystems include:

| Platform | Reference positioning |
|---|---|
| Runway | AI video generation and creative workflows |
| Midjourney | AI image generation |
| Kling AI | AI video generation |
| Pika | Accessible AI video creation |
| Leonardo AI | Image generation and creative controls |
| Adobe Firefly | Commercial creative ecosystem |
| Freepik AI | Integrated creative tools |
| ComfyUI | Advanced customizable inference workflows |

These references establish product positioning and do not represent a verified current feature or pricing comparison.

### 4.1 Target differentiators

- Independent credit purchases without mandatory subscription.
- Transparent generation cost before submission.
- Simple and Advanced creative modes.
- Flexible AI model selection.
- Automatic credit restoration for system failures.
- Independent GPU orchestration.
- Private-by-default media management.
- Configurable subscription and credit policies.
- Future integration of company-owned GPU infrastructure.

## 5. Product Scope and MVP

The MVP contains 38 approved feature requirements (37 original plus D-103 WRK-10).

Feature inclusion in the software architecture does not guarantee immediate commercial activation. Actual availability depends on validated model capabilities, infrastructure, licensing and economics.

### 5.1 Image Generation — 7 features

- [ ] IMG-01 — Text-to-Image
- [ ] IMG-02 — Image-to-Image
- [ ] IMG-03 — Negative prompts
- [ ] IMG-04 — Reference images
- [ ] IMG-05 — Aspect ratio and resolution selection
- [ ] IMG-06 — Multiple image generation
- [ ] IMG-07 — Image upscaling

### 5.2 Video Generation — 6 features

- [ ] VID-01 — Text-to-Video
- [ ] VID-02 — Image-to-Video
- [ ] VID-03 — Video-to-Video
- [ ] VID-04 — First and last frame control
- [ ] VID-05 — Camera movement controls
- [ ] VID-06 — Duration and aspect ratio selection

### 5.3 Creative Workspace — 10 features

- [ ] WRK-01 — Simple Mode
- [ ] WRK-02 — Advanced Mode
- [ ] WRK-03 — Project management
- [ ] WRK-04 — Generation history
- [ ] WRK-05 — Personal media library
- [ ] WRK-06 — Prompt presets
- [ ] WRK-07 — Favorites
- [ ] WRK-08 — Generated media downloads
- [ ] WRK-09 — Job progress and cancellation
- [ ] WRK-10 — Multilingual AI Prompt Assistant (D-103)

### 5.4 Account and Commerce — 7 features

- [ ] ACC-01 — User registration and authentication
- [ ] ACC-02 — Subscription management
- [ ] ACC-03 — Independent credit purchases
- [ ] ACC-04 — Credit usage history
- [ ] ACC-05 — Generation cost preview
- [ ] ACC-06 — Payment and invoice history
- [ ] ACC-07 — Automatic credit refunds for failed jobs

### 5.5 Administration — 8 features

- [ ] ADM-01 — User management
- [ ] ADM-02 — AI model management
- [ ] ADM-03 — GPU worker management
- [ ] ADM-04 — Job queue monitoring
- [ ] ADM-05 — Pricing and credit configuration
- [ ] ADM-06 — Revenue and usage analytics
- [ ] ADM-07 — Content moderation
- [ ] ADM-08 — Feature enable/disable controls

**Total MVP features: 38**

Supporting security, financial, account lifecycle and infrastructure requirements defined throughout this PRD are mandatory even where they are not separately counted as user-facing features.

## 6. Post-MVP Roadmap

The architecture must support future expansion into:

- Image inpainting and outpainting
- Background removal
- Video extension and upscaling
- AI audio and music generation
- Voice generation
- Timeline-based creative editor
- Custom LoRA training
- Team workspaces
- Enterprise accounts
- Public developer APIs
- Mobile applications
- Community and marketplace
- Visual workflow builder
- Additional storage products
- Dedicated enterprise infrastructure

These features must not expand the initial MVP without explicit approval.

## 7. User Roles and Access Control

Axora will implement granular Role-Based Access Control (RBAC).

### 7.1 User roles

| Role | Primary responsibility |
|---|---|
| Guest | Public website access |
| Registered User | Creative and account functionality |
| Support Agent | Customer support |
| Content Moderator | Content review and enforcement |
| Finance Admin | Payments, refunds and reconciliation |
| Technical Admin | Models, infrastructure and jobs |
| Super Admin | Authorized platform-wide administration |

### 7.2 Mandatory requirements

- Support multiple administrative roles per authorized account.
- Enforce permissions on the backend.
- Separate subscription entitlements from security roles.
- Apply least-privilege access.
- Require MFA for administrative accounts.
- Audit sensitive administrative actions.
- Restrict access to private customer media.
- Require documented reasons for manual financial adjustments.
- Prevent unauthorized cross-account data access.

The complete permission matrix will be approved during system architecture and API contract design.

## 8. Creative Workspace and User Experience

### 8.1 Hybrid workspace

Users may generate content directly without creating a project or organize creative work into dedicated projects.

Generated content will automatically appear in the personal media library, subject to applicable retention policies.

Generation jobs will execute asynchronously. Users may navigate away from the generation screen while jobs continue.

### 8.2 Simple Mode

Simple Mode will provide:

- Prompt input
- Reference media
- Aspect ratio
- Resolution
- Video duration
- Style presets
- Automatic model selection
- Basic motion controls
- Generation cost preview

### 8.3 Advanced Mode

Advanced Mode will support applicable model-specific controls:

- Manual model selection
- Negative prompts
- Seed
- Sampling steps
- CFG or equivalent guidance controls
- Sampler selection
- Advanced camera and motion controls
- Additional supported generation parameters

Controls must be dynamically generated from validated model capabilities.

Unsupported parameters must not be presented as functional.

Advanced Mode will not be exclusively restricted to paid subscribers, although individual models and capabilities may have entitlement restrictions.

### 8.3.1 Multilingual AI Prompt Assistant (D-103)

In Simple and Advanced Mode, offer explicit Translate and Enhance actions for Hindi, Hinglish and other supported languages, producing editable English suggestions and optional negative prompts only where supported. Preserve intent; do not invent unsupported controls, silently replace prompts/model choices, submit generation or debit generation credits. User reviews and applies/edits suggestions; manual prompting always works. Use a provider-independent LLM adapter (OpenAI candidate), separate configurable Free/eligible paid-credit/subscriber daily allowances, bounded tokens, moderation and independent vendor spending limits. No extra purchased-credit deduction approved. Exact quotas, models, rates and budgets deferred. Disclose external processing before submission; short-lived private tasks; no raw prompt logging or automatic learning. D-101 consent OFF, optional lineage requires reviewed rights/retention and explicit consent. [Decision](docs/decisions/D-103-multilingual-prompt-assistant.md) · [data design](docs/database/PROMPT-ASSISTANT.md).

### 8.4 Generation experience

Users must receive clear information regarding:

- Estimated credit cost
- Selected model or generation mode
- Eligible funding source
- Output settings
- Expected media retention
- Job status
- Cancellation availability
- Generation result
- Applicable credit settlement

Artificial or misleading generation progress indicators are prohibited.

## 9. Business and Revenue Model

Axora will implement a hybrid revenue model consisting of:

1. Subscription revenue
2. Independent credit purchases
3. Controlled promotional access

Future revenue channels may include:

- Additional storage
- API usage
- Team subscriptions
- Enterprise licensing
- Dedicated infrastructure
- Custom creative services

Users must be able to purchase credits without purchasing a subscription.

Commercial pricing will not be finalized before hosted API quality, verified rates, usage, failure/cancellation cost and unit-economics benchmarking for the initial release; GPU benchmarking gates subsequent GPU activation.

## 10. Subscription Management

### 10.1 Dynamic subscription engine

Subscription plans must be configurable through authorized administrative functionality.

Illustrative plan names:

- Free
- Starter
- Pro
- Studio

Final plan names, prices and entitlements remain subject to approval.

### 10.2 Configurable subscription properties

- Plan name and description
- Monthly and annual pricing
- Billing currency
- Credit allocation
- Credit allocation frequency
- Model availability
- Generation concurrency
- Queue priority
- Storage quota
- Media retention
- Resolution and duration limits
- Promotional eligibility
- Plan availability
- Regional availability

### 10.3 Plan versioning

Administrators must be able to create, version, publish and archive plans.

Changes must not silently remove benefits already purchased for an active billing period.

Historical subscriptions must retain their applicable commercial and entitlement snapshots. D-076: published pricing changes take effect on the next renewal (monthly or annual), with advance notice and required payment authorization; no unilateral mid-period price or purchased-benefit change or permanent grandfathering engine in MVP.

### 10.4 Subscription upgrades — D-043

Upgrades will activate immediately after successful verification of the required prorated payment.

- Preserve existing valid credits.
- Allocate additional subscription credits proportionally.
- Activate upgraded entitlements immediately.
- Prevent duplicate credit allocations.
- Display upgrade charges before payment confirmation.
- D-077: prorate incremental payment by remaining paid billing period, additional current-cycle credits by the remaining allocation cycle, with credits rounded down to integer units. Keep current renewal anchor. Future allocation cycles use the upgraded plan.

### 10.5 Subscription downgrades — D-043

Downgrades will activate at the end of the current paid billing period.

Existing paid benefits remain available until the effective downgrade date.

Purchased credits remain unaffected.

### 10.6 Subscription cancellation

Cancellation will stop future automatic renewals.

The current subscription remains active until the end of the paid billing period.

After expiry:

- The account transitions to the Free plan.
- Unreserved subscription credits expire according to their allocation policy.
- Purchased credits remain available.
- Applicable storage grace periods are enforced.
- Protected job reservations remain valid.

### 10.7 Renewal failure

The platform will support:

- Configurable payment retries
- Configurable grace periods
- Renewal notifications
- Prevention of duplicate credit allocation
- Continued eligible generation using purchased credits

New subscription credits must not be issued without verified payment or an explicitly authorized entitlement.

### 10.8 Annual subscriptions

Annual billing must support configurable credit allocation frequency, including monthly credit distribution.

Credit allocation cycles may differ from subscription payment cycles.

D-078: billing frequency transitions take effect at current paid billing period end. Same-frequency tier upgrades remain immediate after verified payment. D-079: plan-specific allocation frequency (monthly, quarterly or annual), purchased configuration locked, anchored to activation date with end-of-month clamping and original anchor restored in longer months. Unreserved credits expire at allocation cycle end; valid reservations remain protected. The contract defines precise calculation and idempotency.

## 11. Free Plan and Promotional Access

Free credits are promotional benefits and must not be treated as purchased monetary value.

The Free plan will support configurable:

- Signup promotional credits
- Recurring promotional allocations
- Promotional campaigns
- Daily and monthly usage limits
- Eligible AI models
- Resolution and duration limits
- Generation concurrency
- Queue priority
- Verified-account requirements

### 11.1 Promotional expenditure controls

The administration system must support:

- Global promotional expenditure limits
- Daily and monthly promotional budgets
- Automated suspension when budget limits are reached
- Bot and multi-account abuse prevention
- Campaign-specific restrictions
- Independent disabling of promotional generation

Disabling free generation must not prevent eligible purchased-credit generation.

No fixed promotional credit quantity or recurring allowance is approved at this stage. D-089: promotional-funded generation requests always permit exactly one output; eligible paid-funded requests may use bulk image generation, including purchased credits on Free-plan accounts, subject to applicable model and entitlement caps. Backend enforces the count regardless of frontend behavior.

## 12. Credit System

### 12.1 Credit categories

| Category | Source | Validity |
|---|---|---|
| Subscription | Paid subscription | Applicable allocation cycle |
| Purchased | Independent credit purchase | No expiry, subject to legal validation |
| Free | Promotional access | Configurable |
| Promotional | Campaign or bonus | Configurable |
| Compensation | Approved restoration or adjustment | Issuance-specific |

Compensation credits must retain their applicable funding eligibility and provenance.

### 12.2 Credit precision

One displayed credit equals 1,000 internal credit units.

Minimum accounting precision: 0.001 credits.

All internal credit accounting must use integer units to avoid floating-point errors.

### 12.3 Independent credit purchases

The platform will support:

- Configurable credit packages
- Custom credit purchases
- Volume discounts
- Promotional bonuses
- Minimum and maximum purchase limits
- Versioned credit pricing
- Multiple currencies
- Transaction history

Purchased credits:

- Accumulate across purchases.
- Remain unaffected by subscription cancellation.
- Do not expire under the approved commercial policy, subject to legal validation.
- Cannot be transferred between accounts in the MVP.
- Cannot be redeemed as cash. No voluntary monetary refunds for change of mind or unused purchased credits; applicable exceptional refunds and mandatory legal rights are preserved under D-083 (§22).

## 13. Credit Funding and Category Isolation — D-040

Paid and promotional credit funding must remain isolated.

### 13.1 Funding compatibility

| Funding combination | Allowed |
|---|---|
| Subscription + Purchased | Yes |
| Free + Subscription | No |
| Free + Purchased | No |
| Promotional + Subscription | No |
| Promotional + Purchased | No |

Free and promotional credits belong to the promotional funding class.

Subscription and purchased credits belong to the paid funding class.

Compensation credits inherit the applicable funding class of their original entitlement.

Mixing between promotional subcategories is permitted only where their campaign and eligibility rules explicitly allow it.

### 13.2 Funding selection

The platform must:

- Determine eligible funding sources before job submission; D-080 requires explicit manual selection of PAID or PROMOTIONAL funding, with deterministic automatic allocation within the chosen class (no individual-lot selection).
- Display the selected funding source.
- Prevent unauthorized paid-credit consumption.
- Use subscription credits before purchased credits within an eligible paid funding selection, subject to applicable expiry rules.
- Prioritize earliest-expiring eligible allocations where applicable.
- Preserve transaction-level funding provenance.
- Reject submissions where no permitted funding combination can cover the generation quote.

### 13.3 Example

Available balances:

- Free credits: 50
- Subscription credits: 70
- Purchased credits: 80

Generation cost: 100 credits.

Permitted funding:

- 70 subscription credits
- 30 purchased credits

Remaining balances:

- Free credits: 50
- Subscription credits: 0
- Purchased credits: 50

Free credits remain untouched.

The previously proposed mixed free-and-paid contribution threshold is superseded and must not be implemented.

## 14. Credit Metering and Settlement

### 14.1 Generation quotation

Every generation must have a server-calculated credit quote before submission.

Pricing may depend on:

- AI model
- Generation type
- Resolution
- Duration
- Number of outputs
- Sampling configuration
- Upscaling
- Workflow complexity
- Other validated resource requirements

The quoted amount is the maximum authorized credit charge.

No silent overcharging is permitted.

### 14.2 Settlement rules

| Job outcome | Credit treatment |
|---|---|
| Successful generation | Consume quoted credits |
| Queue cancellation | Release all reserved credits |
| Cancellation before inference | Release all reserved credits |
| Cancellation during inference | Charge verified proportional usage |
| System-side failure | Full credit restoration |
| Internal retry | No additional customer charge |
| Duplicate submission | Prevent duplicate charge |
| Successful but disliked output | Normal charge |
| User-requested regeneration | New generation charge |
| Verified corrupted output | Applicable credit restoration |

### 14.3 Partial cancellation metering

Partial billing may be calculated using validated:

- GPU execution time
- Completed inference steps
- Completed workflow stages
- Model-specific resource consumption

Provisioning, model loading and platform failures must not be charged as completed generation usage.

Partial charges must be rounded down to supported credit precision and must never exceed the original quote. D-082: settle against reserved lots in subscription-first, expiry-aware order; release or lapse unused balances according to D-042. D-084: cancellation and finalization compete atomically; cancellation not accepted once finalization begins. D-088: for independently priced and validated batch outputs, retry only failed outputs within bounded limits, charge only delivered successful outputs, restore failed portions; indivisible workflows use all-or-nothing.

Where reliable partial metering is unavailable, cancellation during active inference must be disabled until validated.

### 14.4 Credit ledger

The ledger must be immutable at the transaction-history level.

Every financial credit operation must record applicable:

- Transaction identifier
- User identifier
- Job identifier
- Credit category
- Funding allocation
- Reserved amount
- Consumed amount
- Released or refunded amount
- Timestamp
- Pricing version
- Expiry information
- Reason
- Authorized administrative actor

Direct untracked balance modifications are prohibited.

All reservation, settlement and refund operations must be atomic and idempotent.

## 15. Credit Reservation and Expiry — D-042

Credits valid at job acceptance must remain protected for the accepted job until settlement or authorized timeout.

### 15.1 Reservation lifecycle

1. Validate quote and credit eligibility.
2. Atomically reserve the required credits.
3. Accept the generation job.
4. Prevent reserved credits from being reused.
5. Execute the generation.
6. Settle or restore credits.
7. Reconcile the reservation.

Unreserved expiring credits must expire normally.

Reserved credits must not become invalid solely because their original allocation cycle expires while the job is pending or running.

### 15.2 Successful generation after expiry

Protected reserved credits may be consumed normally when the job succeeds after the original credit expiry.

### 15.3 Failed generation after expiry

If a system-side generation failure causes reserved credits to expire before they can be returned, the exact lost credit amount must be restored with a new validity of seven days.

The seven-day period begins at the restoration timestamp.

### 15.4 Restoration rules

| Original credit | Treatment after system failure |
|---|---|
| Valid subscription credits | Restore to original allocation |
| Expired subscription credits | Restore with seven-day validity |
| Valid promotional credits | Restore to original allocation |
| Expired promotional credits | Restore with seven-day promotional validity |
| Purchased credits | Restore as non-expiring purchased credits |
| Expired compensation credits | Restore applicable lost credits with seven-day validity |

Restored credits must retain their original funding class and applicable eligibility restrictions.

Promotional credits must never be converted into paid credits through restoration.

### 15.5 User cancellation after expiry

If the user voluntarily cancels a job after the original credit expiry, unused expired credits will lapse.

Unexpired and non-expiring credits must be released normally.

### 15.6 Reservation safeguards

- Configurable queue and execution timeouts
- Automatic reconciliation
- No indefinite reservations
- Duplicate restoration prevention
- Auditable expiry events
- Protection against concurrent spending
- Protection against deliberate expiry-extension abuse

D-081 uses stage-based global timeouts (separate image/video execution limits), bounded retries and a total deadline. Proposed values are defined in the approved design contract and require benchmarking.

## 16. AI Model Architecture

Axora must remain model-independent and inference-engine-independent.

### 16.1 Model registry

Each supported model must have configurable metadata covering:

- Model identity
- Model version
- Generation capabilities
- Supported input and output formats
- VRAM requirements
- System RAM requirements
- Compatible GPU classes
- Supported generation parameters
- Resolution and duration limits
- Benchmark results
- Estimated generation cost
- License information
- Availability status
- Access restrictions
- Safety requirements
- Inference adapter
- Workflow version

### 16.2 Candidate models

Initial evaluation candidates include:

- FLUX model family
- SDXL
- Qwen-Image
- Wan 2.2
- LTX model family
- HunyuanVideo
- Real-ESRGAN

These are evaluation candidates, not approved commercial deployments.

Specific model versions, quantization formats, licenses and hardware compatibility must be verified independently.

### 16.3 Model selection

Simple Mode may provide:

- Auto
- Fast
- Economy
- Quality

Advanced Mode may provide manual selection of eligible models.

Automatic selection must not silently increase the customer's authorized generation cost.

### 16.4 Inference engines

Hosted inference APIs are the initial commercial execution route (D-102); Wan and LTX are evaluation candidates only. ComfyUI remains the candidate self-managed inference engine for later rented/owned GPU execution.

The architecture must support:

- Mock inference engine
- Hosted inference API adapters
- ComfyUI integration
- Custom Python inference pipelines
- Additional inference engines
- Future specialized model-serving systems

Business logic must not be directly embedded in inference workflows.

## 17. GPU Orchestration

Axora will implement a hybrid GPU orchestration architecture.

GPU scheduling is a mandatory platform capability and must not depend on manual GPU provisioning for each customer job.

### 17.1 Infrastructure strategy

Initial commercial deployment uses approved hosted inference APIs, without provisioning customer-job GPUs. Retain the GPU scheduler and worker interfaces, test them with simulated capacity, and validate rented/owned GPU routes separately after the API-first launch or in parallel only with separately approved resources.

Future deployment must support:

- Company-owned GPU workers
- Dedicated rented GPU servers
- Multiple cloud GPU providers
- Hybrid local and cloud execution
- Cloud overflow capacity

Company-owned infrastructure may be prioritized when available and economically suitable.

### 17.2 GPU scheduler responsibilities

- Job-to-model compatibility
- GPU availability discovery
- VRAM and resource matching
- Cost-aware routing
- Worker provisioning
- Model loading
- Queue scheduling
- Worker health monitoring
- Automatic scaling
- Failure recovery
- Adaptive idle management
- Worker termination
- Infrastructure budget enforcement

### 17.3 Worker lifecycle

1. Receive eligible queued job.
2. Identify compatible available workers.
3. Reuse a suitable warm worker when economical.
4. Provision a worker if necessary and authorized.
5. Load required model and workflow.
6. Execute inference.
7. Upload generated output.
8. Report execution metrics.
9. Settle job and credits.
10. Reuse or terminate worker according to idle policy.

### 17.4 Model storage

Model weights may remain on persistent storage where supported and economically justified.

VRAM residency must be managed dynamically.

The system must not assume that models remain loaded in VRAM after worker termination.

### 17.5 GPU provider candidates

Potential evaluation providers include:

- RunPod
- GridShare
- Vast.ai
- E2E Networks
- Other compatible GPU providers
- Dedicated rental providers

No GPU provider is commercially approved.

Provider-owned hardware is preferred where practical, subject to availability, cost, reliability and security evaluation.

### 17.6 Mandatory expenditure controls

- No unauthorized paid GPU provisioning.
- Configurable maximum hourly expenditure.
- Configurable daily and monthly expenditure.
- Worker idle limits.
- Maximum worker counts.
- Maximum concurrent generation jobs.
- Automatic termination safeguards.
- Emergency provisioning disable control.

## 18. Job Management and Queue Architecture

Generation jobs must be asynchronous and durable.

### 18.1 Conceptual job lifecycle

- Submitted
- Validating
- Queued
- Provisioning
- Loading model
- Processing
- Uploading
- Moderating output
- Completed
- Failed
- Cancelled

These are conceptual states. Exact state names, transitions and terminal conditions require API contract approval.

### 18.2 Queue requirements

- Durable job storage
- Priority scheduling
- Entitlement-based concurrency
- Idempotent submission
- Controlled retries
- Worker health checks
- Worker leases or equivalent ownership controls
- Timeout handling
- Failure recovery
- Cancellation
- Dead-letter or equivalent failure handling
- Credit reservation reconciliation
- Administrative monitoring

Jobs must not be marked successful until required output validation, moderation, storage and financial settlement conditions are satisfied.

## 19. Storage and Generated Media Retention

Storage quotas and retention periods must be independently configurable.

Media must be private by default.

### 19.1 Generated media retention

| Account and funding policy | Retention |
|---|---|
| Free plan, promotional generation | 24 hours |
| Free plan, eligible paid-credit generation | Initially 7 days, configurable |
| Paid subscription | Applicable plan retention |
| Downgraded account | Applicable transition and grace policy |

Retention begins at successful generation completion.

The seven-day paid-credit retention default remains subject to storage economics validation.

The applicable retention policy must be captured when the job is accepted and must not be silently shortened.

Paid subscription entitlement determines applicable plan retention for eligible generations.

Free-and-paid contribution thresholds are not applicable because those funding classes cannot be mixed.

### 19.2 Storage requirements

- Private object storage
- Authorized media access
- Expiring signed URLs or equivalent secure access
- Storage usage tracking
- Retention countdowns
- Expiry notifications where applicable
- Automatic cleanup
- Manual deletion
- Controlled downgrade grace periods and storage eligibility: D-090 blocks lower paid-plan activation until the target storage quota is met. Cancellation/expiry must remain available; no forced higher renewal. Free transition may restrict new storage and apply disclosed grace/cleanup of eligible excess media while preserving guaranteed purchased retention and allowing download/deletion.
- Separation of media retention from financial record retention

Generation history and credit transaction records may remain after generated media expires, subject to account deletion and applicable retention policies.

## 20. Uploaded Media Management — D-041

Uploaded reference media will follow a hybrid storage model.

### 20.1 Media classifications

| Media type | Storage treatment |
|---|---|
| Temporary reference | Temporary job-associated storage |
| Saved reference | Personal media library |
| Project media | Project-associated storage |
| Worker temporary files | Internal processing storage |
| Generated media | Generated output retention policy |

### 20.2 Temporary reference media

Reference uploads are temporary by default.

Temporary references must be deleted 24 hours after the associated job reaches a terminal state, unless explicitly saved or required by another active authorized job.

Abandoned uploads must expire through a configurable cleanup policy.

### 20.3 Saved media

Users may explicitly select:

- Save to Library
- Add to Project

Saved media will count toward applicable storage quotas and follow the relevant retention policy.

### 20.4 Mandatory safeguards

- File type validation
- File size validation
- Security scanning
- Private access
- Active job dependency protection
- User-controlled deletion
- Temporary GPU file cleanup
- No model training without explicit customer consent

Exact saved-media quotas, retention periods and abandoned-upload timeouts remain pending storage validation and API contract design.

## 21. Payment Architecture

Axora will implement a provider-independent payment engine.

### 21.1 Initial payment market

India will be the initial commercial market.

The platform will target support for eligible:

- UPI
- UPI AutoPay
- Debit and credit cards
- Net banking
- Recurring payment mandates

Actual availability depends on payment provider approval and merchant eligibility.

### 21.2 Payment provider candidates

- Razorpay
- Cashfree
- PayU
- Stripe
- Paddle
- PayPal
- Other eligible providers

No payment provider is finalized.

### 21.3 Payment requirements

- Provider adapter architecture
- Server-side payment verification
- Signed webhook validation
- Idempotent event processing
- Hosted or provider-secured checkout
- Payment status reconciliation
- Refund support
- Chargeback support
- Subscription mandate cancellation
- Multiple currencies
- Transaction history
- Invoice integration

Axora must not store raw card details or CVV.

Existing recurring mandates must not be assumed transferable between payment providers.

## 22. Payment Refunds and Chargebacks — D-044 (amended by D-083)

Axora adopts a no-voluntary-monetary-refund policy for discretionary purchases, while retaining transaction-level financial protection and authorized exceptions. D-083 supersedes D-044's former eligibility for unused purchased-credit refunds. The policy must be clearly disclosed before payment; applicable mandatory consumer rights, payment disputes and legal requirements prevail. Promotional credits and small credit packs enable evaluation before larger purchases.

### 22.1 Refund eligibility

| Scenario | Treatment |
|---|---|
| Failed payment with deduction | Reconciliation and applicable refund |
| Duplicate payment | Duplicate amount refund |
| Payment without credit allocation | Verified allocation or refund |
| Change of mind / no longer needs service | No voluntary monetary refund |
| Unused, partially consumed or fully consumed purchased credits | No voluntary monetary refund merely because credits are unused or the customer changes their mind |
| Successful but disliked output | No voluntary refund |
| Payment received but contracted service not provided | Verified delivery or applicable exceptional monetary refund |
| Unauthorized payment | Investigation and applicable legal process |
| Subscription cancellation | Stop future renewals; retain paid-period access; no voluntary monetary refund |
| System-side generation failure | Credit restoration |

Mandatory legal refund rights override internal commercial policies.

### 22.2 Transaction-level credit tracking

Purchased credit allocations must retain association with:

- Original payment
- Purchase amount
- Currency
- Pricing version
- Discounts
- Taxes
- Issued credits
- Consumed credits
- Remaining credits potentially affected by an authorized exceptional refund
- Refund history

### 22.3 Refund safeguards

Credits associated with an authorized exceptional monetary refund must be frozen or reserved during processing where appropriate. Refund amounts must be reconciled against the original payment, issued credits, prior refunds and applicable adjustments; no refund calculation based solely on unused credit quantity or current package prices. No self-service change-of-mind refund flow.

Successful monetary refunds must revoke the corresponding refunded credits.

Failed or rejected refund requests must release eligible frozen credits.

Refund and chargeback processing must prevent duplicate financial recovery.

### 22.4 Chargeback handling

When a payment dispute is raised:

- Freeze associated unused credits where appropriate.
- Investigate payment and consumption records.
- Apply risk-based temporary restrictions where justified.
- Revoke associated credits upon confirmed payment reversal.
- Record consumed-credit deficits separately.
- Preserve unrelated purchased credits.
- Provide dispute resolution and appeal mechanisms.

If the dispute resolves in Axora's favor, eligible frozen credits must be restored.

Legitimate unauthorized-payment claims must not automatically be classified as fraud.

### 22.5 Outstanding commercial parameters

- Exceptional refund claim windows and mandatory rights
- Refund processing duration
- Payment gateway charges
- Tax adjustment treatment
- Promotional bonus adjustments
- Chargeback recovery procedures

These require payment provider and legal validation.

## 23. Taxation, Invoicing and Financial Records

Axora will implement an extensible tax and invoicing architecture.

### 23.1 India-first tax support

The platform must support configurable:

- GST
- CGST
- SGST
- IGST
- Tax-inclusive pricing
- Tax-exclusive pricing
- GSTIN collection
- Applicable place-of-supply logic

Actual tax rates, registrations, service classifications and invoicing obligations require professional verification.

### 23.2 International readiness

Future expansion must support:

- Additional currencies
- VAT
- Regional GST systems
- Tax identification numbers
- Country-specific tax rules
- External tax calculation providers
- Merchant-of-record integrations where appropriate

### 23.3 Financial accounting requirements

- Versioned pricing and tax rules
- Unique invoice identifiers
- Immutable issued invoice records
- PDF invoice generation
- Credit notes
- Refund records
- Payment fee tracking
- Gross and net settlement tracking
- Reconciliation
- CSV financial exports

Monetary accounting must use integer minor units or appropriate fixed-decimal precision.

Monetary balances and credit balances must remain separate accounting concepts.

Unused purchased-credit liabilities and revenue recognition require accounting validation.

## 24. Content Moderation and Creative Freedom

Axora will follow a balanced creative freedom policy.

The platform must support legitimate artistic, fictional, educational and commercial creativity while preventing prohibited and exploitative usage.

### 24.1 Generally permitted categories

- Commercial creative content
- Fictional characters
- Artistic content
- Educational content
- Product visualization
- Cinematic content
- General entertainment

### 24.2 Context-dependent categories

- Fictional violence
- Horror
- Medical and anatomical content
- Political content
- Religious content
- Real-person likenesses
- Restricted artistic nudity

These require context, rights, consent and applicable policy evaluation.

### 24.3 Prohibited categories

- Child sexual exploitation
- Non-consensual intimate content
- Explicit sexual content in the initial product
- Fraudulent impersonation
- Terrorist propaganda
- Illegal or exploitative content
- Other content prohibited by applicable law and approved policy

### 24.4 Moderation architecture

The platform must support:

- Independent policy engine
- Input moderation
- Output moderation
- Automated classification
- Human review
- Multilingual moderation
- Versioned policies
- Reporting
- Appeals
- Audited administrative access
- External moderation adapters where required

Moderation must fail safely when mandatory safety checks cannot be completed.

### 24.5 Moderation-related credit treatment

- Pre-generation rejection: no generation charge.
- System moderation failure: full applicable credit restoration.
- Permitted input resulting in prohibited output: withhold output and restore credits.
- Deliberate policy evasion: hold for authorized review.
- Successful appeal: restore applicable credits or entitlements.

Purchased credits must not be automatically confiscated as punishment.

## 25. Account Enforcement and Appeals

Axora will implement risk-based account enforcement.

### 25.1 Enforcement capabilities

- Request rejection
- Warnings
- Temporary generation restrictions
- Temporary account restrictions
- Human-reviewed suspension
- Permanent account restrictions
- Emergency protective restrictions

Accidental or ambiguous violations should not automatically result in punitive strikes.

### 25.2 Proposed escalation defaults

| Violation | Proposed action |
|---|---|
| Accidental or ambiguous | Guidance or request rejection |
| Confirmed minor violation | Warning |
| Repeated violation | Temporary restriction, initially 24 hours |
| Continued or serious violation | Temporary restriction, initially 7 days |
| Severe or persistent violation | Human-reviewed permanent restriction |

Exact durations remain subject to policy and legal validation.

### 25.3 Appeals

Users must have access to an appeal process.

The system must support:

- Appeal submission
- Enforcement reason
- Human review
- Audit history
- Reversal
- Entitlement restoration where applicable

A 72-hour initial appeal response target and 90-day minor-strike expiry are proposed operational defaults, not guaranteed service commitments.

Restricted users must retain appropriate access to invoices, subscription cancellation and appeal functionality.

## 26. Account Deletion and Recovery — D-045 (amended by D-086)

Account deletion must remain independent of subscription cancellation and enforcement actions.

### 26.1 Single deletion lifecycle

After verified customer confirmation, deactivate the account for one 30-day recovery period. Record the deactivation timestamp and recovery deadline. Verified recovery is available before the deadline. At the deadline, close the recovery window and automatically initiate irreversible permanent deletion, subject to required financial reconciliation and justified retention. Physical cleanup may complete asynchronously and must be verified.

D-086 supersedes D-045's separate verified immediate self-service deletion option. There is no alternate routine immediate-deletion endpoint. Applicable mandatory legal requests and retention obligations must be addressed through authorized exceptional handling; this does not introduce another customer-facing deletion mode.

### 26.2 Pre-deletion review

Before confirmation, users must receive information about:

- Remaining credit balances
- Active subscriptions
- Pending generation jobs
- Eligible refunds
- Pending financial disputes
- Generated media
- Uploaded media
- Projects
- Applicable deletion consequences

Users must have an opportunity to download eligible media and resolve authorized exceptional refunds or financial disputes under D-083. Account deletion is not an independent entitlement to a voluntary refund of unused purchased credits.

### 26.3 Deletion processing

The system must:

- Verify account ownership.
- Obtain explicit confirmation.
- Stop future automatic renewals.
- Revoke active sessions.
- Prevent new generations.
- Resolve pending job reservations.
- Process eligible financial obligations.
- Deactivate the account and persist its 30-day recovery deadline.
- Automatically initiate permanent cleanup when the deadline is reached, unless verified recovery completed before that deadline.
- Reconcile and verify cleanup; prevent duplicate cleanup or a race between recovery and irreversible deletion.

### 26.4 Credit treatment

| Credit category | Deletion treatment |
|---|---|
| Free credits | Lapse upon permanent deletion |
| Promotional credits | Lapse upon permanent deletion |
| Subscription credits | Normal expiry rules |
| Purchased credits | Explicitly disclose remaining non-refundable entitlement before permanent deletion; preserve applicable exceptional refund rights under D-083 |
| Compensation credits | Applicable original eligibility and expiry |
| Reserved credits | Settle or release pending jobs |

Purchased credits must not be silently confiscated. During the recoverable deactivation period, eligible non-refunded credits remain recoverable under the approved policy; verified permanent deletion ends remaining entitlements after explicit disclosure, subject to applicable mandatory rights and financial reconciliation.

Any non-refundable remaining entitlement must be clearly disclosed before permanent deletion, subject to applicable law.

### 26.5 Recovery period

During the single 30-day recovery window:

- Verified account recovery is permitted.
- Unexpired eligible credits may be restored.
- Refunded credits must not be reissued.
- Expired credits must not receive automatic extensions.
- Media continues to follow its original retention policy.
- Automatic subscription renewal must not restart without valid authorization.

### 26.6 Permanent deletion

The deletion process must remove eligible:

- Personal profile information
- Authentication credentials
- Generated media
- Uploaded media
- Projects
- Personal library
- Generation history
- Prompts
- Personal preferences

Financial, legal, security and fraud records may be retained only where justified or legally required.

Retained records must have restricted access and must not be repurposed for marketing or model training.

Backup copies must expire through approved secure retention procedures.

Permanent deletion is irreversible for the customer.

## 27. Technology Architecture

Axora will follow a Python-first, Java-migration-ready architecture.

### 27.1 Proposed implementation stack

| Layer | Technology |
|---|---|
| Frontend | React |
| Frontend language | TypeScript |
| Build tooling | Vite |
| Styling | Tailwind CSS |
| Backend | Python FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| Validation | Pydantic |
| Queue infrastructure | Redis-backed queue |
| GPU scheduler | Python |
| GPU workers | Python |
| Initial inference engine | Approved hosted inference APIs; ComfyUI candidate for later self-managed GPU |
| Object storage | S3-compatible storage |
| API contract | OpenAPI 3.1 |
| Authentication | JWT-based access and refresh architecture |
| Frontend testing | Vitest and Playwright |
| Backend testing | Pytest |
| CI/CD | GitHub Actions |
| Containerization | Docker |

Exact versions, queue implementation and dependency selection will be finalized in Phase 1.

### 27.2 Architectural strategy

The initial backend will follow a modular architecture, preferably a modular monolith where practical.

Logical business domains must remain separated:

- Identity
- Users
- Subscriptions
- Credits
- Payments
- Tax and invoicing
- Generation jobs
- Media
- Moderation
- Administration
- GPU orchestration

GPU scheduling and inference workers must remain independently deployable.

### 27.3 Future Java migration

The architecture must support gradual migration of appropriate business services to Java Spring Boot if commercially or technically justified.

Requirements include:

- Language-independent API contracts
- Versioned JSON job messages
- Explicit service boundaries
- Database migration compatibility
- Contract and integration testing
- Independent inference workers
- A single authoritative writer for financial ledger operations

Future Java migration is optional and must not be treated as an MVP requirement.

## 28. Infrastructure and Deployment

### 28.1 Initial infrastructure strategy

Development will target low-cost or free-tier infrastructure where feasible.

Potential initial deployment:

| Component | Candidate |
|---|---|
| Frontend | Netlify |
| Backend | Railway or Render |
| Database | Managed PostgreSQL |
| Queue | Managed Redis or compatible service |
| Object storage | S3-compatible provider, including R2 candidate |
| Inference | Mock workers during development; approved hosted APIs for initial commercial release |
| CI/CD | GitHub Actions |

Actual free-tier availability, limits and commercial eligibility have not been verified.

Zero-cost development is a target, not a guaranteed outcome.

### 28.2 Environment separation

The platform must support:

- Local development
- CI/testing
- Development deployment
- Staging
- Production

Environments must maintain isolated:

- Credentials
- Databases
- Storage
- Payment configurations
- GPU permissions
- Administrative access

Development and staging must not initiate unauthorized real payments or paid GPU provisioning.

### 28.3 Portability requirements

- Docker-based backend and worker deployment
- Environment-based configuration
- No hardcoded secrets
- Provider adapters where practical
- Database migrations
- Backup and restoration
- Health checks
- Centralized logging
- Monitoring
- Rollback capability
- Documented deployment procedures

The platform must support future migration to dedicated or company-owned infrastructure.

## 29. Security and Privacy

Mandatory security requirements include:

- Secure password hashing
- Access and refresh token protection
- Session revocation
- Administrative MFA
- Backend authorization
- Rate limiting
- Input validation
- File upload validation
- Secure object storage
- Signed media access
- Encrypted transport
- Appropriate encryption at rest
- Secure secret management
- Webhook signature verification
- Payment idempotency
- Credit ledger integrity
- Administrative audit logs
- Cross-account isolation
- Dependency vulnerability monitoring
- Backup and recovery procedures

### 29.1 Customer media privacy

Customer media must be private by default.

Access by authorized personnel must be limited to justified operational, support, moderation or legal requirements and must be auditable.

Customer content must not be used for model training without explicit opt-in consent. D-101 adds optional consented preference collection subject to [rights, retention, revocation and activation gates](docs/decisions/D-101-consent-based-preference-learning.md). No training or datasets/export are approved; no impact on ordinary service, billing or retention.

## 30. Performance and Reliability

### 30.1 Proposed platform engineering targets

| Metric | Target |
|---|---|
| LCP, p75 | ≤ 2.5 seconds |
| INP, p75 | ≤ 200 milliseconds |
| CLS, p75 | ≤ 0.1 |
| Standard read API, p95 | ≤ 300 milliseconds |
| Standard write API, p95 | ≤ 500 milliseconds |
| Job submission acknowledgement | ≤ 1 second |
| Credit settlement processing | ≤ 2 seconds |
| Job status propagation | ≤ 2 seconds |
| Monthly production availability | 99.9% |
| Duplicate financial settlement | Zero tolerated |
| Unauthorized cross-account exposure | Zero tolerated |

These are engineering targets, not contractual service guarantees.

External payment processing, media transfers and AI inference latency are excluded from standard API latency targets where applicable.

### 30.2 AI performance benchmarks

The following must be measured before commercial activation:

- GPU provisioning latency
- Model loading latency
- Generation latency
- Cold-start latency
- GPU utilization
- Peak VRAM usage
- System RAM usage
- Concurrent generation capacity
- Output quality
- Cost per successful generation
- Failure rate
- Retry expenditure
- Storage expenditure

### 30.3 Recovery objectives

Proposed production targets:

- Daily backups at minimum
- Point-in-time recovery
- Recovery Point Objective: 15 minutes
- Recovery Time Objective: 4 hours

Actual feasibility must be validated against selected production infrastructure.

## 31. Administration and Analytics

The administration platform must provide authorized access to:

- User management
- Subscription configuration
- Credit package configuration
- Promotional budgets
- AI model registry
- GPU provider configuration
- Worker management
- Job monitoring
- Pricing rules
- Storage policies
- Payment reconciliation
- Refund management
- Chargeback management
- Content moderation
- Account enforcement
- Appeals
- Account deletion requests
- Feature flags
- Audit logs

### 31.1 Business analytics

Target analytics include:

- Registered users
- Active users
- Paying customers
- Subscription conversion
- Credit purchase revenue
- Subscription revenue
- Generation volume
- Credit consumption
- GPU expenditure
- Storage expenditure
- Promotional expenditure
- Refund rates
- Chargeback rates
- Model profitability
- Generation success rates

Analytics must respect customer privacy and access permissions.

## 32. Visual Identity and Branding

### 32.1 Placeholder identity

- Product name: Axora
- Company name: Riaxel
- Repository name: Axora

Both product and company names are placeholders.

Domain purchase, trademark verification, final company identity, final logo and final tagline are deferred.

### 32.2 Visual direction

The product will use a premium technology-oriented visual identity combining:

- Cyber blue
- Technology blue
- Black
- Cool white
- Neutral supporting tones

### 32.3 Theme support

- Dark theme as initial default
- Light theme
- System theme
- Persistent user theme preference

### 32.4 Proposed color palette

| Purpose | Candidate color |
|---|---|
| Primary cyber blue | #00B8FF |
| Secondary blue | #0075D9 |
| Dark background | #080C12 |
| Dark surface | #111B29 |
| Light background | #F5F8FC |
| Light surface | #FFFFFF |
| Supporting neutral | #8493A8 |

Exact colors, typography, logo, accessibility validation and component styling will be finalized during Phase 3.

### 32.5 Configurable branding

Branding must be centrally configurable, including:

- APP_NAME
- COMPANY_NAME
- APP_TAGLINE
- APP_LOGO
- APP_DOMAIN
- API_BASE_URL
- SUPPORT_EMAIL
- LEGAL_ENTITY_NAME

Branding configuration must extend to emails, invoices, SEO metadata and legal documents.

Historical financial records must preserve their original issued identity.

## 33. AI Model Licensing and Legal Compliance

### 33.1 Commercial licensing strategy

Axora will prioritize AI models that permit commercially sustainable hosted inference.

Paid model licenses may be considered where justified by profitability and separately approved.

Before production activation, each model must undergo verification of:

- Commercial inference rights
- Paid SaaS usage rights
- Hosted API rights
- Output usage rights
- Revenue restrictions
- Geographic restrictions
- Attribution requirements
- Modification rights
- Quantization restrictions
- Redistribution restrictions

No model may be commercially activated without approved license verification.

### 33.2 Model licensing records

The model registry must record:

- License name
- License version
- License source
- Verification date
- Applicable restrictions
- Approval status

### 33.3 Customer intellectual property

Customers retain their applicable rights in uploaded content.

Generated content usage rights depend on applicable law, model licensing and platform terms.

Axora must not unnecessarily claim ownership of customer content.

The platform may obtain limited processing rights necessary to provide its services.

Exclusive copyright protection for AI-generated outputs must not be guaranteed.

### 33.4 Required legal documents

- [ ] Terms of Service
- [ ] Privacy Policy
- [ ] Acceptable Use Policy
- [ ] Refund and Cancellation Policy
- [ ] Subscription and Billing Policy
- [ ] Cookie Policy
- [ ] AI-Generated Content Policy
- [ ] Intellectual Property and Copyright Policy
- [ ] Data Retention and Deletion Policy
- [ ] Grievance and Complaint Policy
- [ ] Content Takedown Policy
- [ ] Third-Party Service Disclosures

### 33.5 Regulatory evaluation

Applicable obligations must be evaluated before launch, including relevant:

- Indian data protection requirements
- Indian information technology requirements
- Indian GST and consumer protection requirements
- EU GDPR and AI Act requirements for future expansion
- UK GDPR requirements
- Applicable US federal and state requirements
- Payment security and PCI DSS responsibilities

This PRD does not establish verified legal compliance.

## 34. Commercial Launch Strategy

Axora will follow a controlled phased launch.

### Stage 1 — Internal Alpha

- Mock and real inference testing
- Functional verification
- Credit settlement testing
- Security testing
- Infrastructure expenditure testing

### Stage 2 — Invite-Only Beta

- Restricted customer access
- Controlled generation budgets
- Feedback collection
- Model quality evaluation
- Payment testing where authorized

### Stage 3 — Limited Public Beta

- Configurable registration limits
- Limited model availability
- Controlled concurrency
- Promotional expenditure limits
- Production monitoring

### Stage 4 — Commercial Launch

- Verified payment integration
- Approved commercial pricing
- Validated infrastructure
- Approved model licenses
- Published legal policies
- Operational support readiness

### Stage 5 — International Expansion

- Additional currencies
- Regional payment providers
- Regional tax requirements
- Regional compliance
- Additional infrastructure regions

Image and video workflows will be architecturally supported from development.

Actual API-first launch may be image-only or include validated video capabilities, depending on API quality, availability, commercial rights, costs and operational feasibility. Enable only verified capabilities via feature flags. No rented/owned GPU requirement for launch; no mandatory provider or rate is selected.

## 35. Development Roadmap

### Phase 0 — Product and Business Planning

- [x] Product vision
- [x] Target audience
- [x] Competitor positioning
- [x] MVP scope
- [x] User roles
- [x] User experience strategy
- [x] Revenue model
- [x] Credit policies
- [x] AI model strategy
- [x] GPU strategy
- [x] Moderation strategy
- [x] Legal and licensing strategy
- [x] Branding direction
- [x] Risk and feasibility strategy
- [x] Additional business decisions D-040 through D-045
- [x] Consolidated PRD final review draft
- [x] Final PRD approval
- [x] GitHub documentation update
- [x] Phase 0 closure

### Phase 1 — System Architecture

- [ ] Architecture diagrams
- [ ] Domain and service boundaries
- [ ] Technology validation
- [ ] Infrastructure design
- [ ] Deployment topology
- [ ] Security architecture
- [ ] Environment strategy
- [ ] Architecture approval

### Phase 2 — Database and API Contract

- [x] Database entity design
- [x] Financial ledger design
- [x] Database relationships
- [x] OpenAPI 3.1 contract
- [x] Authentication contracts
- [x] Job and payment state machines
- [x] Queue message schemas
- [x] Error and idempotency standards
- [x] API contract approval

### Phase 3 — UI/UX Design

- [ ] Design system
- [ ] Dark and light themes
- [ ] Public website design
- [ ] Creative workspace design
- [ ] Account and billing design
- [ ] Administrative interface design
- [ ] Responsive layouts
- [ ] Accessibility validation
- [ ] Design approval

### Phase 4 — Frontend Development

- [ ] Frontend foundation
- [ ] Public website
- [ ] Creative workspace
- [ ] Projects and media library
- [ ] Subscription and billing interfaces
- [ ] Administrative interfaces
- [ ] Mock API integration
- [ ] Frontend testing and approval

### Phase 5 — Backend Development

- [x] D-101 design, versioned contract and target schema validated in disposable CI; owner approved and authorized Phase 5 resume.
- [ ] Implement consent, preference domain and retention hooks in Phases 5–10. Activation gated on actual auth, licensing, UI and security QA.

- [x] Backend foundation and scoped PostgreSQL integration (109 tables)
- [x] Foundation domain modules and private local media infrastructure
- [x] 27 scoped operations; actual auth, billing, dispatch, public media mutations and admin deferred
- [x] Foundation testing and owner closure approval, effective on approved integration

### Phase 6 — Authentication and Authorization

D-104: registration uses `POST /api/v1/auth/registration-requests`, a generic 202 acknowledgement (including existing email), then existing email verification/resend and separate sign-in. No session or raw token before verified email; MFA remains applicable. Legacy registration contract remains frozen and inactive. Require trusted Origin, abuse limits, safe delivery and validation before exposure. [Decision](docs/decisions/D-104-verification-first-registration.md).

- [x] D-104 registration decision and versioned API design approved
- [ ] Registration and login
- [ ] Token management
- [ ] Account recovery
- [ ] RBAC
- [ ] Administrative MFA
- [ ] Session security
- [ ] Account lifecycle
- [ ] Security validation

### Phase 7 — Subscriptions, Credits and Payments

- [ ] Subscription engine
- [ ] Credit ledger
- [ ] Funding class isolation
- [ ] Reservation and expiry
- [ ] Refund and chargeback handling
- [ ] Payment adapters
- [ ] Tax and invoice engine
- [ ] Financial reconciliation
- [ ] Financial integrity testing

### Phase 8 — Job Queue and Hybrid Execution Scheduler

- [ ] Durable queue
- [ ] Job lifecycle
- [ ] Worker registry
- [ ] GPU scheduling logic
- [ ] Provider-neutral execution routing and hosted API/GPU adapter interfaces (mock only until approved)
- [ ] Budget controls
- [ ] Cancellation and retry handling
- [ ] Scheduler testing

### Phase 9 — Mock Inference Workers

- [ ] Simulated image generation
- [ ] Simulated video generation
- [ ] Sample media output
- [ ] Progress reporting
- [ ] Failure simulation
- [ ] Cancellation simulation
- [ ] Credit settlement simulation
- [ ] End-to-end workflow validation
- [ ] D-103 prompt service, test adapter and authenticated frontend integration

### Phase 10 — Administration and Analytics

- [ ] Administrative permissions
- [ ] User management
- [ ] Model management
- [ ] Worker management
- [ ] Financial administration
- [ ] Moderation administration
- [ ] Analytics
- [ ] Audit logs
- [ ] D-103 quota policy, flags and independent spending controls

### Phase 11 — Security and System Testing

- [ ] Unit testing
- [ ] Integration testing
- [ ] Contract testing
- [ ] End-to-end testing
- [ ] Security testing
- [ ] Financial concurrency testing
- [ ] Backup and recovery testing
- [ ] Privacy validation including D-103 task isolation, prompt safety, expiry, quota abuse and reconciliation

### Phase 12 — Hosted AI API Benchmarking

- [ ] Commercial license, resale, data handling and exact model-version verification
- [ ] Hosted provider evaluation (Wan/LTX and image candidates; no selection yet)
- [ ] Image/video quality, capabilities, latency, availability and limits
- [ ] Actual billable usage, failure/cancellation costs and unit economics
- [ ] Owner approval of provider candidates, budget and benchmark results, including multilingual LLM quality/rights/cost

### Phase 13 — Real Hosted Inference API Integration

- [ ] Approve additive schema and contract changes before implementation (D-102 impact review)
- [ ] Versioned execution route, secure adapter, request identity and provider reconciliation
- [ ] Provider spend caps, retry/cancellation, output ingestion, moderation and credit settlement
- [ ] Actual approved image/video generation, failure recovery and scoped frontend integration
- [ ] D-103 live LLM adapter after separate approval

### Phase 14 — Performance and Commercial Validation

- [ ] Production load testing
- [ ] Cost per generation validation
- [ ] Subscription pricing
- [ ] Credit package pricing
- [ ] Promotional budget
- [ ] Storage quota validation
- [ ] Payment provider approval
- [ ] Legal review
- [ ] Commercial feasibility approval

### Phase 15 — API-first Beta and Commercial Launch

- [ ] Internal alpha
- [ ] Invite-only beta
- [ ] Limited public beta
- [ ] Feedback and corrections
- [ ] Production readiness review
- [ ] Final launch approval
- [ ] Commercial launch

### Phase 16 — Rented GPU Benchmarking and Hybrid Execution

- [ ] Separately authorize GPU spend; benchmark capacity, quality, VRAM/RAM, latency, failure and all-in cost against hosted APIs
- [ ] Approve and activate compatible ComfyUI/worker routes; retain API fallback subject to exact capability, rights and quote
- [ ] Validate hybrid dispatch, capacity limits, scaling and recovery

### Phase 17 — Owned GPU Infrastructure and Optimization

- [ ] Validate sustained demand, utilization, total ownership cost and hosting/power/maintenance feasibility
- [ ] Separate hardware investment approval, secure deployment and recovery tests
- [ ] Optimize model loading, workloads and hybrid overflow; optional future model research subject to rights and separate approval

## 36. Development Governance

### 36.1 Repository

Repository: https://github.com/joyskr/Axora

Required governance files:

- AGENTS.md
- PROJECT_CONTEXT.md
- PHASES.md
- Approved PRD
- Approved API contract

### 36.2 Branching strategy

Once the required branches are established:

Feature or phase branch → develop → main

Main must represent approved stable work.

### 36.3 API contract governance

The approved OpenAPI contract will be the authoritative interface specification.

Developers and AI coding agents must not:

- Invent undocumented endpoints.
- Introduce incompatible request or response schemas.
- Silently modify approved business rules.
- Bypass authentication or authorization.
- Implement undocumented financial behavior.

Contract changes require explicit review and approval.

### 36.4 Phase governance

Each phase must follow:

1. Scope definition
2. Implementation
3. Testing
4. Evidence collection
5. User review
6. Explicit approval
7. Documentation update
8. Approved integration

PROJECT_CONTEXT.md and PHASES.md must be updated after approved phase or task completion.

### 36.5 Expenditure governance

No paid infrastructure, model license, GPU reservation or external commercial service may be purchased or activated without explicit authorization.

## 37. Risk and Feasibility Register

| Risk | Mitigation |
|---|---|
| GPU unavailability | Multiple provider adapters and queue management |
| Limited development budget | Mock inference and free-tier-first development |
| High generation cost | Benchmark-based pricing and routing |
| Cold-start delays | Warm worker reuse and adaptive idle policies |
| Model licensing restrictions | Mandatory license verification |
| Promotional abuse | Isolated funding, limits and budget caps |
| Credit overspending | Atomic reservations and immutable ledger |
| Payment fraud | Transaction verification and risk controls |
| Chargebacks | Credit freezes and deficit tracking |
| Storage expenditure | Quotas, retention and temporary uploads |
| Provider dependency | Portable infrastructure and adapters |
| Data exposure | Private storage and backend authorization |
| Account abuse | Layered moderation and enforcement |
| Model quality variability | Benchmarking and controlled model availability |
| Excessive MVP scope | Phase-based approvals and feature flags |
| Branding availability | Placeholder identity and central configuration |
| Regulatory uncertainty | Professional legal and accounting review |
| Infrastructure failure | Durable queues, backups and recovery |

## 38. Approved Decision Register

Historical decision identifiers are preserved. Gaps in numbering are intentional and are not filled with invented decisions.

| Decision | Approved outcome |
|---|---|
| D-001 | Image and video-ready architecture |
| D-008 | Initial Axora by Riaxel identity, subsequently superseded by D-039 |
| D-012 | B2C and B2B audience |
| D-013 | Balanced competitive positioning |
| D-014 | 37-feature MVP |
| D-015 | Granular RBAC |
| D-016 | Hybrid creative workspace |
| D-017 | Freemium, subscription and pay-as-you-go |
| D-018 | Hybrid credit validity |
| D-019 | Proportional cancellation billing |
| D-020 | Model and inference-engine independence |
| D-021 | Hybrid GPU orchestration |
| D-022 | Independent layered moderation |
| D-023 | Flexible commercial licensing |
| D-024 | Adaptive premium visual identity |
| D-025 | Controlled phased launch |
| D-026 | Dynamic subscription engine |
| D-027 | Configurable promotional free tier |
| D-028 | Dynamic independent credit purchases |
| D-029 | Dynamic storage and 24-hour free retention |
| D-030 | Python-first, Java-migration-ready architecture |
| D-031 | Portable hybrid infrastructure |
| D-032 | Provider-independent payment engine |
| D-033 | Extensible tax and invoice engine |
| D-034 | Balanced creative freedom |
| D-035 | Risk-based account enforcement |
| D-036 | Hybrid performance and reliability strategy |
| D-037 | Model-specific credit metering |
| D-038 | Dynamic generated media retention |
| D-039 | Deferred final branding and domain selection |
| D-040 | Free and paid credit isolation |
| D-041 | Hybrid uploaded media management |
| D-042 | Protected reservations and seven-day credit restoration |
| D-043 | Immediate upgrade and scheduled downgrade |
| D-044 | Controlled refunds and chargeback protection; unused-credit voluntary refund eligibility superseded by D-083 |
| D-045 | Account deletion and recovery; separate immediate self-service option superseded by D-086 |
| D-083 | No voluntary monetary refunds with mandatory exceptions (amends D-044; preserves failed-generation credit restoration and chargeback controls) |
| D-086 | Single 30-day deactivation and automatic permanent deletion lifecycle (amends D-045; removes self-service immediate deletion) |
| D-076–079 | Next-renewal pricing protection, dual-cycle proration, scheduled billing-frequency transitions, anchored configurable allocation |
| D-080–082 | Manual funding selection, stage timeouts, subscription-first settlement |
| D-084–085 | Atomic finalization boundary, dedicated moderation review and appeals |
| D-087–090 | Central cleanup, controlled batch retry and settlement, single promotional output, storage-eligible downgrade |
| D-101 | [Consent-based human preference collection and AI learning architecture](docs/decisions/D-101-consent-based-preference-learning.md); additive API v1.1.0 |
| D-102 | [API-first commercial launch + progressive hybrid infrastructure](docs/decisions/D-102-api-first-progressive-hybrid.md); provider-neutral launch, no GPU purchase/rental required, technical extension pending review |
| D-103 | [Multilingual AI Prompt Assistant](docs/decisions/D-103-multilingual-prompt-assistant.md); WRK-10, additive API v1.2.0 |
| D-104 | [Verification-first Registration](docs/decisions/D-104-verification-first-registration.md); additive API v1.3.0 |

Full Phase 2 design decisions: [D-057–D-090](docs/decisions/PHASE-2.md).

## 39. Outstanding Implementation and Validation Decisions

The following are intentionally deferred and do not represent unresolved Phase 0 product direction.

### 39.1 Phase 1 — Architecture

- Exact dependency versions
- Queue implementation
- Deployment topology
- Service boundaries
- Infrastructure providers
- Infrastructure regions
- Hosting limits and costs
- Observability implementation

### 39.2 Phase 2 — Database and API Contract

The 34 D-057–D-090 outcomes and the five approved technical refinements are specified in the approved [API contract v1.0.0](contracts/README.md), [relational schema](docs/database/schema.sql) and [lifecycle invariants](docs/database/LIFECYCLES.md). Independent OpenAPI and PostgreSQL 17.12 DDL/representative SQL checks passed ([review evidence](docs/database/REVIEW.md)). Owner approved the consolidated review on 30 December 2026; the first immutable compatibility baseline and regression checks are established. Actual service conformance and operating values remain deferred.

Still to validate during implementation and commercial preparation: transaction-level credit accounting and exceptional refund reconciliation; payment-provider and tax rules; promotional compatibility and actual values; cross-allocation-frequency upgrade calculations, benchmark-informed timeouts and operational cleanup; real auth/RBAC, concurrency, storage, worker fencing and security/compatibility tests. No new features or commercial policy changes from the technical refinements.

### 39.3 Phase 3 — Design

- Final design system
- Typography
- Exact color palette
- Component styling
- Navigation
- Responsive layouts
- Accessibility implementation

### 39.4 Phases 12–14 — Commercial Validation

- Final AI models and versions
- Commercial model licenses
- Hosted inference providers and exact endpoint capabilities, rates, rights, regional processing and cancellation/reconciliation limits
- Generation speed
- Maximum generation resolution
- Maximum video duration
- Concurrent customer capacity
- Credit cost formulas
- Subscription prices
- Credit package prices
- Promotional credit quantities
- Promotional budgets
- Storage quotas
- Paid media retention
- Exceptional refund claim windows and applicable mandatory rights
- Payment gateway selection
- Tax and accounting treatment
- Legal compliance

GPU providers, configurations, VRAM/RAM, utilization and self-managed cost/quality benchmarking remain deferred to Phases 16–17. See [D-102 technical impact review](docs/database/API-FIRST-IMPACT.md) for additive schema/contract design before implementation.

### 39.5 Deferred branding

- Final company name
- Final product name
- Domain acquisition
- Trademark verification
- Final logo
- Final tagline

## 40. MVP Acceptance Criteria

The MVP may be considered technically ready when:

- Approved software features are implemented and tested.
- Image and video workflows are supported through the approved architecture.
- Commercially enabled models pass licensing and technical validation.
- Generation jobs execute through the approved queue and worker system.
- Credit reservations and settlements are atomic and idempotent.
- Free and paid credits cannot be improperly mixed.
- Failed jobs restore eligible credits correctly.
- Expired credits lost through system failures receive seven-day restoration.
- Subscription transitions follow approved rules.
- No voluntary monetary refunds; authorized exceptions, generation credit restoration and chargebacks preserve financial integrity.
- Media retention and upload cleanup function correctly.
- Account deletion and recovery follow approved policies.
- Private media remains protected.
- Administrative permissions are enforced.
- Moderation and enforcement workflows are operational.
- Performance and reliability targets are evaluated.
- No unauthorized paid infrastructure is provisioned.
- Required security, legal and commercial reviews are completed.

Technical MVP readiness does not independently authorize commercial launch.

## 41. Phase 0 Closure Criteria

- [x] Product vision and positioning approved.
- [x] MVP scope approved.
- [x] Business model approved.
- [x] Architecture direction approved.
- [x] Credit and subscription policies approved.
- [x] Storage and media policies approved.
- [x] Moderation and licensing strategies approved.
- [x] D-040 through D-045 approved.
- [x] Consolidated PRD final review draft prepared.
- [x] Final PRD reviewed and approved by project owner.
- [x] Approved PRD committed to repository as part of this Phase 0 closure.
- [x] PROJECT_CONTEXT.md updated.
- [x] PHASES.md updated.
- [x] Phase 0 closed with all remaining validation items deferred to their designated phases.

## 42. Document Approval

**Document version:** 1.6

**Business decision status:** D-057–D-090, consolidated Phase 2 contract v1.0.0 and PRD v1.3 approved 30 December 2026

**Consolidated v1.0 baseline:** Approved by project owner, 29 December 2026; retained in Git history

**Revision history:** v1.1 approved D-083 refund policy and related consistency references (including account deletion). v1.2 approves revised D-086, replacing two self-service deletion modes with a single 30-day deactivation/recovery period followed by automatic irreversible cleanup. v1.3 consolidates individually approved renewal, billing, funding, cancellation, bulk/partial-output and storage transition policies. No new MVP feature count; system-failure restoration and chargeback protections retained. v1.4 adds D-101 consent-based preference architecture and additive API v1.1.0. v1.5 adds D-102 API-first launch and progressive hybrid execution. v1.6 adds D-103 WRK-10 (38 total features); generation credit and payment policies unchanged. v1.7 adds D-104 verification-first registration (38 features unchanged).

**Repository status:** Phases 0–2 approved design baselines; closure evidence and integration tracked in PHASES.md and the promotion PRs.

**Current phase:** Phase 6 auth/RBAC complete and integrated; Phase 7 billing and credits in progress. D-105 additive contract and schema review required before activation; D-102/D-103 technical implementation, provider selection and cost authorization remain gated.

This document is the authoritative product requirements baseline. Subsequent modifications must be versioned, documented and approved.

---

**END OF DOCUMENT**

## D-105 launch policy

[D-105](docs/decisions/D-105-controlled-trial-coupons-referrals.md) governs launch configuration for D-027/D-028. Each verified new user can activate one low-cost image generation within a 24-hour trial window, subject to the monthly trial API budget. Coupons discount purchases. The first successful qualifying referral payment grants both parties segregated promotional credits. Monetary settings follow API benchmarking.
