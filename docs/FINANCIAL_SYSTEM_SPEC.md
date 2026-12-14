# FMStar Financial System — Technical Implementation Contract

This document defines the backend contract for subscriptions, payments, entitlements, and advertising. It is a specification, not a live payment integration.

## Current deployment facts
The current Render configuration runs the Python service `python3 server_3000.py` from branch `FMStar--v2`. The repository does not currently establish a verified payment provider, merchant account, durable financial database, or signed payment webhook. Therefore real charges must remain disabled.

## Required server-side modules
Implement as isolated modules without changing the existing studio UI or removing existing endpoints:
- `billing/catalog.py`: immutable plan catalog and server-side prices.
- `billing/subscriptions.py`: subscription lifecycle and entitlement checks.
- `billing/provider.py`: provider adapter interface; no provider-specific assumptions.
- `billing/webhooks.py`: signature verification, event deduplication, and reconciliation.
- `billing/ads.py`: ad eligibility, frequency caps, and reward verification.
- `billing/storage.py`: durable database repository and migrations.

Do not store payment card numbers or CVV. Use provider-hosted checkout/tokenization. Store provider customer/payment/subscription identifiers only when needed.

## Proposed API (all authenticated routes must enforce account ownership)
- `GET /api/v1/billing/plans`: public plan descriptions; prices only when configured for the selected market/currency.
- `GET /api/v1/billing/me`: current user's subscription and entitlements.
- `POST /api/v1/billing/checkout`: authenticated request; server selects plan and price, creates provider checkout, returns a hosted checkout URL.
- `POST /api/v1/billing/subscriptions/{id}/cancel`: authenticated owner cancellation; does not silently refund.
- `POST /api/v1/billing/webhooks/{provider}`: public provider callback protected by cryptographic signature verification and event deduplication.
- `GET /api/v1/billing/transactions`: authenticated, account-scoped transaction history.
- `GET /api/v1/ads/config`: ad policy and placements for the current entitlement.
- `POST /api/v1/ads/rewards/claim`: server verifies provider-signed reward callback before crediting once.

## Data model requirements
- Users: existing stable user/account ID.
- Plans: plan_id, duration, currency, amount_minor_units, enabled, entitlement_limits, ad_policy.
- Subscriptions: id, user_id, plan_id, provider, provider_subscription_id, status, starts_at, ends_at, auto_renew_consent_at, canceled_at.
- Transactions: id, user_id, provider_event_id, provider_transaction_id, amount_minor_units, currency, status, created_at.
- WebhookEvents: provider, event_id, signature_verified, processed_at, processing_result; unique(provider,event_id).
- Entitlements: user_id, feature/limit, valid_from, valid_until, source_subscription_id.

Amounts are integers in the currency's minor unit; never trust amount, currency, user_id, plan price, or entitlement values supplied by the browser.

## Required security controls
1. Require authenticated user sessions for checkout, cancellation, transaction history, and entitlement-sensitive operations.
2. Enforce ownership on every subscription/transaction lookup (prevent IDOR).
3. Verify webhook signatures using the provider's official algorithm and raw request body.
4. Use idempotency keys for checkout and unique provider event IDs for webhook processing.
5. Use database transactions/locking so concurrent webhook deliveries cannot grant duplicate access.
6. Reconcile subscription status with the provider; browser redirects never activate plans.
7. Keep provider secrets in server environment variables only; never log secrets or full payment payloads.
8. Rate-limit checkout, cancellation, and reward claims; record security audit events.
9. Use sandbox credentials and test cards only in non-production.
10. Keep `PAYMENTS_ENABLED=false` until provider, persistence, authentication, webhook verification, and tests are all complete.

## Advertising controls
- Free tier: ads may be shown with a server-defined frequency cap.
- Paid tier: no ads by default.
- No ads on checkout, account security, or payment confirmation screens.
- Rewarded ads: credit only after a verified provider callback; enforce one-time event IDs and daily caps.
- Do not use private prompts, generated content, payment data, or sensitive profile data for ad targeting.

## Acceptance tests before launch
- Failed, canceled, pending, and successful checkout.
- Forged/invalid webhook signature rejected.
- Duplicate and out-of-order webhook delivery.
- User A cannot read/cancel User B subscription or transaction.
- Browser redirect without verified webhook does not grant access.
- Concurrent duplicate webhook cannot grant duplicate entitlement.
- Renewal failure, cancellation, expiration, and refund.
- Price/currency tampering from client is ignored.
- Rewarded-ad callback forgery and replay rejected.
- No secrets or card data in frontend bundle, logs, repository, or APK.
- Existing studio routes and UI regression tests pass.

## Deployment environment placeholders
Set only in the backend host's secret manager after selecting a provider:
- `PAYMENTS_ENABLED=false`
- `PAYMENT_PROVIDER=`
- `PAYMENT_API_KEY=`
- `PAYMENT_WEBHOOK_SECRET=`
- `PAYMENT_ENVIRONMENT=sandbox`
- `BILLING_DATABASE_URL=`

Never commit real values. Do not enable production charges merely by setting a frontend flag.
