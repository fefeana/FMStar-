# Supabase setup for FMStar

Target branch: \`FMStar--v2\`. This directory defines the first database migration; it does not connect to or modify a hosted project by itself.

## Environment variables

### Browser / Next.js frontend
Set these in the frontend hosting environment (and locally in \`frontend/.env.local\`):

- \`NEXT_PUBLIC_SUPABASE_URL\`: Project URL from Supabase Project Settings → API.
- \`NEXT_PUBLIC_SUPABASE_ANON_KEY\`: Publishable/anon key from the same page. This key is public by design and is safe only with RLS enabled.

### Backend / Render
Only set these if/when the server-side persistence adapter is enabled:

- \`SUPABASE_URL\`: Project URL.
- \`SUPABASE_SERVICE_ROLE_KEY\`: Secret service-role key; server-side secret only. Never prefix it with \`NEXT_PUBLIC_\`, commit it, put it in Android, or paste it into chat.
- \`SUPABASE_DB_URL\`: Direct/session-pooler PostgreSQL connection string, only for server tools that explicitly need PostgreSQL. Prefer the Supabase connection pooler for long-lived/serverless workloads and keep its password secret.

Do not configure a service-role key in the browser. Do not assume that a non-empty environment variable means the database is reachable.

## Migration

1. Confirm the intended Supabase project ref and that it is a development project or has a verified backup.
2. Inspect the hosted project's existing tables, auth providers, and storage buckets. This initial migration intentionally fails if its table names already exist; do not rename/drop existing objects to force it through.
3. Install Supabase CLI and authenticate locally (\`supabase login\`).
4. Link the correct project (\`supabase link --project-ref <project-ref>\`).
5. Review the SQL, then apply it to the development project with \`supabase db push\`.
6. Run the database tests with \`supabase test db\`.

The migration uses Supabase Auth UUIDs and \`auth.uid()\`. It creates \`creations\` to match the current dashboard query and adds profiles, projects, assets, generation_jobs, job_events, library_items, and server-only provider_connections. It does not create Storage buckets or migrate Firebase/Room records.

## RLS model

- User-owned records use \`owner_id = auth.uid()\` (profiles use \`id = auth.uid()\`).
- Job events are append-only for authenticated clients and must belong to the caller's own job.
- Published library catalog metadata is readable by authenticated users; writes are reserved for server-side service-role operations.
- Provider connection metadata has RLS enabled but no browser policies or browser grants.
- Service-role credentials bypass RLS and must stay server-side.

## Verification boundaries

The repository CI can validate code and migration structure without secrets. A real read/write test must run against the linked development project with two distinct authenticated test users, and must verify cross-user reads/writes are denied. Do not use production user data for smoke tests. Keep the transaction rollback and remove any test accounts created for the test.
