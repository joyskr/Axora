# D-053 — Provider-independent hybrid authentication

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§6–7, 26–29 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Axora-owned identity, sessions and granular RBAC with established libraries and pluggable OAuth/OIDC; short-lived JWT, rotating refresh, secure HttpOnly browser cookies, revocation, Argon2id password hashing, admin MFA.

## Alternatives and rationale
Fully managed auth creates dependency; fully bespoke auth increases maintenance and security risk.

## Consequences and implementation boundaries
Server-side permissions, account isolation, CSRF protection, MFA/audit and secure sessions; Google sign-in proposed, not mandatory; team/enterprise functionality future-ready only.

Approval establishes architecture direction, not implemented or operational capability.
