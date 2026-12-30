# D-083 — No voluntary monetary refunds with mandatory exceptions

**Status:** Approved (Option D)  
**Approval:** Project owner, 2026-12-30  
**Phase:** 2 — Database & API Contract  
**Baseline:** [PRD v1.1](../../PRD.md), §§22, 26; amends D-044

## Decision

No voluntary monetary refunds for a customer's change of mind, unused or partly used purchased credits, or disliked successful outputs. Subscription cancellation stops future renewal; the current paid period remains protected. Promotional credits and small credit packs enable trial before larger purchases.

Exceptional monetary refunds remain possible for verified payment errors (e.g. duplicate charges), undelivered contracted service where applicable, unauthorized-payment investigation outcomes, and mandatory consumer rights. Policy disclosure before checkout and legal/provider verification are required before commercial activation.

System-side generation failures continue to restore eligible credits automatically, including D-042's seven-day restoration where applicable. This is not a routine payment refund. Transaction-level freezes, chargeback dispute handling, consumed-credit deficits and protection of unrelated credits remain in force. No ordinary self-service unused-credit refund flow. Account deletion does not create a voluntary refund entitlement; explicitly disclose remaining entitlement and preserve legally required exceptions.

## Implications

Maintain the modular refund/chargeback and reconciliation schema (D-064/065) for exceptional cases, with original payment provenance, verified events, audited authorization, idempotency and appropriate credit freeze/revocation/release. No automatic unused-credit refund based on pack price. Exceptional refund calculation, tax treatment, legal eligibility and provider rules require commercial verification.

This amendment changes only refund eligibility and related consistency references. It does not complete Phase 2, alter approved credit expiry/restoration, or activate paid services.
