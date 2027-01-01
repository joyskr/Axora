# Phase 6 review — Public signup vs email verification

**Status:** Resolved by owner approval of [D-104](../decisions/D-104-verification-first-registration.md), 2027-01-01. Public implementation pending.

The frozen `POST /api/v1/auth/register` declares HTTP 201 LoginResult, which cannot represent a pending email verification. D-104 adds `POST /api/v1/auth/registration-requests` with generic 202 acknowledgement and no cookies, raw tokens, account identifiers or duplicate-email disclosure. The legacy register endpoint remains frozen and inactive. Verification/resend and subsequent sign-in use existing contracts.

Internal `register_pending_verification` atomically provisions workspace and hashed challenge; `authenticate_ordinary_password` permits sessions only after active verified identity and applicable role/MFA checks. Before public exposure: trusted Origin, rate limits, restricted identity grants, delivery adapter and safe retries, terms configuration, session/CSRF handling, MFA branch, browser integration and tests. No real email or paid resource authorized.
