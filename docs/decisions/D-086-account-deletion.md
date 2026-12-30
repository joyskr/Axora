# D-086 — Single 30-day deactivation and automatic permanent deletion lifecycle

**Status:** Approved (revised Option B)  
**Approval:** Project owner, 2026-12-30  
**Phase:** 2 — Database & API Contract  
**Baseline:** [PRD v1.2](../../PRD.md), §26; amends D-045

## Decision

Use one account deletion flow. On verified explicit user confirmation, deactivate the account, persist the start time and 30-day recovery deadline, stop future subscription renewals, revoke sessions, block new generations, reconcile pending jobs and authorized payment exceptions. Verified recovery is permitted only before the deadline. At expiry automatically close recovery and initiate permanent cleanup; physical deletion may complete asynchronously and must be verified. The earlier separate verified immediate self-service deletion option under D-045 is removed.

Normal credit expiry and media retention continue during deactivation. Disclose remaining non-refundable entitlement before confirmation under D-083. Restored accounts do not automatically renew, and must not receive expired or refunded credits. Mandatory legal obligations and justified retention remain exceptional authorized processing, not another self-service mode.

## Rationale

A single recovery flow reduces API, state-machine and testing complexity and protects against accidental irreversible deletion. Account status and deletion request status remain distinct.

## Implementation boundaries

Use atomic recovery/deadline transition and idempotent cleanup with auditable deletion verification. Reject recovery at or after the stored deadline. Account ownership verification and restricted retention remain mandatory. Future multi-member organization deletion is a separate concern and is not activated in the MVP. Phase 2 schema and contract remain pending.
