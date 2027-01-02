# D-105 — Controlled image trial, coupons and referrals

Approved on 2 January 2027 for the API-first launch.

- A new verified user may activate one trial image on a designated low-cost image model. The entitlement expires 24 hours after activation. Trial eligibility covers single-image generation only. Free media retention follows its own 24-hour clock.
- Enforce a platform-wide monthly trial API spending cap. Reserve the expected provider cost before dispatch, including concurrent requests. Pause trial admissions when the remaining budget cannot cover a generation. Paid generation uses its own funding and budget.
- A coupon discounts the eligible purchase price at checkout. The campaign defines the discount and eligible purchases.
- On the referred customer's first successful qualifying payment, award promotional credits once to the referrer and referred customer. Enforce self-referral and duplicate-reward checks. Apply D-040 promotional funding segregation.
- Determine the eligible model, trial credit value, monthly budget, qualifying purchase threshold, coupon discounts, referral grant sizes and referral credit validity after API cost benchmarking. A small independent credit pack remains available alongside optional subscriptions.
