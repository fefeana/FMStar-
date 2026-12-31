# FMStar staged authentication security tests

This branch is a non-production preparation branch. The test Worker in `worker/security/test-worker.js` is never imported by `worker/index.js` and is not configured in `wrangler.toml`.

## What the HTTP integration suite does

Run:

```sh
node --test tests/security/*.test.js
```

The HTTP suite starts a local Node HTTP server on loopback and sends real HTTP requests to a test-only Worker `fetch(request, env, ctx)` adapter. It uses fabricated user UUIDs, fake JWT-shaped tokens, a mocked Supabase Auth `/auth/v1/user` endpoint, and an in-memory task store that simulates privileged server-side access.

This is HTTP-level integration against the Worker fetch contract, **not** execution inside the Cloudflare Workers runtime, not a deployed Worker Preview, and not a real Supabase Auth/Postgres integration.

## Test isolation and boundaries

- No request is sent to the configured Supabase project. The project URL in `wrangler.toml` is not used by these tests.
- No real user, secret, production database, production KV namespace, or deployed Worker is used.
- The RLS checks use a mock policy evaluator only. They do not execute PostgreSQL RLS or validate actual grants/policies.
- The service-role test demonstrates that a privileged store can read all rows while the Worker route must still enforce owner checks.
- Fake JWT signatures are accepted only through the explicit mock Auth endpoint mapping. This does not validate Supabase JWT cryptographic verification in a live Auth project.
- Task ownership checks run through test-only routes; the production `worker/index.js` routes remain unchanged and do not import this test Worker.
- The local HTTP adapter runs under Node.js, not Miniflare/Wrangler/Cloudflare runtime.

## Production blockers

- A separately provisioned Supabase Test Project and test-only credentials are required before live Auth and PostgreSQL RLS tests can run.
- The production Worker currently uses `SUPABASE_SERVICE_KEY` for task operations; service_role bypasses RLS. Do not rely on RLS alone until task access is moved to user-scoped JWT requests or the Worker enforces owner filtering on every privileged query.
- The current production Worker exposes task creation and GET status routes only; PATCH/DELETE are covered only in the test-only route adapter and are not claims about production endpoints.
- The KV get/put limiter is eventually consistent and non-atomic. Use a Durable Object or an atomic limiter before treating it as a production abuse-control boundary.
- Review the actual database schema, legacy rows, grants, policies and rollback plan before any separately approved migration.
