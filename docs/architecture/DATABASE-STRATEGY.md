# FMStar Database Strategy

Status: approved architecture direction; implementation is intentionally staged.
Target branch: `FMStar--v2`.
Primary database: Supabase PostgreSQL.
Local/offline store: Android Room.
Firebase: optional legacy integration only; not a competing source of truth.

## Current repository findings

- `frontend/src/lib/supabaseClient.ts` creates a Supabase client from `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`, defaulting both to empty strings. No SQL migration/schema files were found in the inspected repository tree.
- `frontend/src/lib/firebase.js` initializes Firestore and Storage with hard-coded demo-looking project values and a mock API-key fallback. These values do not establish a working Firebase project or a production connection.
- Android `FMStarDatabase` is a real Room database with `saved_poems` and `studio_recordings` entities. Its repository currently stores records locally while setting cloud-synced flags and logging PostgreSQL/GCS success. Those claims must not be treated as evidence of cloud persistence.
- Python `server_3000.py` stores generation tasks in a process-local in-memory dictionary. Tasks can disappear on restart and are not a durable job database.
- Render starts the compatibility wrapper `backend/server_3000.py`, which delegates to the root `server_3000.py`. The configured health path `/api/agent/status` is implemented in that server.
- The repository also contains multiple Go modules. Their presence alone does not prove that those services are deployed or connected to the same database.

## Source-of-truth rules

1. Supabase PostgreSQL is the authoritative cloud store for accounts, projects, generated assets, job records, and the shared library.
2. The browser may use only the Supabase publishable/anon key. Row Level Security (RLS) must protect every user-owned table.
3. Supabase service-role credentials must remain server-side in deployment secrets. They must never be placed in browser bundles, Android resources, Git, or logs.
4. Android Room remains a local/offline cache. A local write is not a cloud sync; sync status stays false or pending until the server confirms persistence.
5. Firebase must not receive new authoritative writes while this migration is being designed. Keep the integration dormant/optional until all imports, usage, stored data, and project ownership are verified.
6. Do not delete Room, Firebase configuration, or existing records as part of the initial rollout.

## Proposed logical data model

- `profiles`: application profile keyed to the authenticated Supabase user.
- `projects`: user-owned creative projects and studio settings.
- `assets`: metadata for generated prompts, images, audio, video, and exports; binary files live in private Supabase Storage buckets or a separately approved object store.
- `generation_jobs`: durable job state, provider/model metadata, progress, errors, and ownership.
- `job_events`: append-only progress/audit events for SSE or polling clients.
- `library_items`: catalog metadata for instruments, rhythms, maqamat, voices, effects, templates, and licensed resources. Each item records source, license, permitted uses, and attribution requirements.
- `provider_connections`: non-secret provider configuration metadata only. Actual API secrets stay in server-side secret storage.

This is a logical proposal, not an applied SQL schema. Exact columns, foreign keys, retention, and RLS policies depend on the chosen authentication and asset lifecycle.

## Safe implementation sequence

### Phase 1 — configuration and access model
- Confirm the Supabase project and authentication method.
- Define environment-variable names and deployment ownership.
- Make missing configuration fail clearly without crashing unrelated UI modules.
- Verify RLS and private storage access before connecting user data.

### Phase 2 — schema and migrations
- Add versioned SQL migrations only after the auth and ownership model is confirmed.
- Add indexes, constraints, RLS policies, and least-privilege grants.
- Test migrations against a disposable development project first.

### Phase 3 — server integration
- Add a server-side persistence adapter for projects, assets, jobs, and job events.
- Replace process-local task storage with durable records while preserving the existing API contract.
- Keep provider keys server-side and redact them from diagnostics.

### Phase 4 — client integration
- Connect the web client with the publishable key and RLS.
- Keep Android Room as offline-first storage; sync through authenticated backend endpoints.
- Mark records synced only after a confirmed server response.

### Phase 5 — controlled migration and retirement
- Inventory any real Firebase collections/storage objects and Room user data.
- Back up and validate counts/checksums before migration.
- Migrate in batches, compare results, and retain rollback capability.
- Retire Firebase only after verified zero usage and explicit approval.

## Non-goals for this phase

- No live database credentials are assumed.
- No existing data is migrated or deleted.
- No Firebase or Room dependency is removed.
- No production deployment is triggered.
- No claim of cloud sync is valid until an end-to-end authenticated write/read test passes.
