# Supabase setup for FMStar AI Studio

Target GitHub branch: `FMStar--v2`.

This folder contains versioned database migrations. Committing a migration does **not** connect to, resume, or modify a hosted Supabase project.

## Project identity and safety

- Product name: `FMStar AI Studio`.
- Configure the actual Supabase project ref only after confirming the active project in the Supabase dashboard.
- Do not assume the old paused project is the target.
- Before applying migrations, inspect existing tables, Auth settings, Storage buckets, and backups.
- The migrations are additive; do not drop tables or overwrite user data to force deployment.

## Environment variables

### Browser / static frontend

- `API_BASE_URL`: public HTTPS base URL of the FMStar backend; this is not a secret.
- `SUPABASE_URL`: Supabase project URL, if the browser-side Auth adapter is enabled.
- `SUPABASE_ANON_KEY`: publishable/anon key only; use only with RLS enabled.

For a Next.js build, use the framework's public-variable prefix only for the URL and publishable key. Never expose a service-role key.

### Backend / Render

- `SUPABASE_URL`: Supabase project URL.
- `SUPABASE_SERVICE_ROLE_KEY`: server-only secret; never put it in HTML, GitHub Pages, Android, or committed files.
- `SUPABASE_DB_URL`: optional PostgreSQL connection string for controlled server-side migration tooling only.
- `OMNIROOT_BASE_URL`, `OMNIROOT_API_KEY`, `OMNIROOT_MODEL`: server-side model gateway configuration.
- `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`: optional server-side provider credentials.
- `FMSTAR_SECRET_KEY`: backend application secret.
- `PORT`: hosting-platform assigned port.

Use real values only in the hosting provider's secret/environment settings. Keep `.env` ignored and commit placeholders only.

## Current schema

The initial migration creates profiles, projects, creations, assets, generation_jobs, job_events, library_items, and server-only provider_connections. The follow-up billing migration adds:

- `subscription_plans`: weekly, monthly, and yearly plan definitions.
- `user_subscriptions`: a user's purchased plan and its active period.
- `payment_transactions`: payment attempts and provider references, without storing card numbers or security codes.
- `user_entitlements`: server-issued feature access.

The billing schema is designed for one-time payments. It does not enable automatic renewal. Payment confirmation and entitlement writes must be performed by a trusted backend after verifying the payment provider's signed callback/API response. Never trust a browser success message as proof of payment.

## Apply and verify migrations

1. Confirm the intended active Supabase project and its project ref.
2. Verify a recent backup or use a fresh development project.
3. Inspect existing objects and compare them with the migration files.
4. Install Supabase CLI and authenticate with `supabase login`.
5. Link only the confirmed project using `supabase link --project-ref <confirmed-project-ref>`.
6. Review the migration diff before applying with `supabase db push`.
7. Run database tests and verify RLS with two separate test users.

The repository currently stores the schema only. No hosted Supabase migration has been applied by this commit.
