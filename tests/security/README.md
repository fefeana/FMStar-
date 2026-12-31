# FMStar staged authentication security tests

This branch is a non-production preparation branch. Nothing in this directory is imported by `worker/index.js`, and the SQL draft is not connected to a migration runner.

## Run locally

```sh
node --test tests/security/*.test.js
```

The suite uses fabricated user UUIDs, fake JWT-shaped tokens, a mocked Supabase Auth `/auth/v1/user` response, and an in-memory KV fake. It does not contact the real Supabase project or read real user records.

## Important limits

- The tests validate isolated helper behavior, not live Worker routes.
- JWT payload decoding is only a preflight check. Identity is accepted only after Supabase Auth confirms the token through `/auth/v1/user`.
- Task ownership helpers are not yet wired into task GET/PATCH/DELETE routes.
- Current Worker service-role calls bypass RLS. RLS policies alone cannot protect those calls.
- The KV get/put limiter is best-effort and non-atomic; use a Durable Object or a dedicated atomic limiter before production.
- The SQL file is a draft. Inspect the actual schema, legacy rows, grants, and policies before any separately approved database change.
- Flutter source was not found in the inspected repository tree; the available Supabase frontend client is a TypeScript client using a public/anon key. This is not a full APK binary or external Flutter repository scan.
