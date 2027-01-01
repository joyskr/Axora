# D-104 — Verification-first Registration with Additive API Contract Extension

**Status:** Approved by owner, 2027-01-01 · Phase 6. Runtime implementation pending.

## Decision

- Add `POST /api/v1/auth/registration-requests` in v1.3.0, using existing Registration input and generic HTTP 202 response `{"verification_required": true}`. Never issue tokens, cookies, IDs or a duplicate-email indicator.
- For eligible new email, atomically provision pending identity, personal organization and hashed one-time verification challenge. Existing email receives the same acknowledgement without account mutation or new challenge. Use existing verification/resend operations and separate login after verification; existing MFA protections remain.
- Require trusted Origin, rate limits, server-owned delivery after commit with safe bounded retry, configured legal terms, restricted identity grants, and generic responses resistant to account enumeration. Never log password or raw challenge.
- Preserve v1.0.0, v1.1.0, v1.2.0 and their interfaces exactly. Frozen `/api/v1/auth/register` stays inactive; no fabricated session, MFA result, or silent incompatible response. No new migrated tables or MVP feature count.
- Public exposure gated on actual endpoints, verification/recovery security, rate limits, delivery test adapter and browser integration; live provider and any spend require separate approval.

## Rationale

The legacy 201 LoginResult allows only session or MFA; neither truthfully models pending email verification. A small additive extension preserves previous clients and verification-first security without changing business policies.

[Contract](../../contracts/README.md) · [Review](../database/AUTH-REGISTRATION-REVIEW.md).
