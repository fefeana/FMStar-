# FMStar AI Studio — Master Roadmap
**Review date:** 2026-12-08  
**Repository:** https://github.com/fefeana/FMStar-  
**Default branch reviewed:** main  
**Status:** Planning baseline; no production code changed by this document.

## Executive decision

Keep the root `index.html` as the canonical public entry page. Do not replace it, rename it, or silently switch the default interface. Keep the FMStar backend and the separately hosted OmniRoute service as distinct deployables with distinct environment variables and health checks.

The immediate goal is not to add arbitrary RAM. It is to remove architectural ambiguity, prove each feature works end-to-end, and make the platform horizontally scalable with persistent job and asset storage.

## Findings verified in the current repository

1. **Several competing application layers exist.** The repository contains a root HTML experience, additional HTML studios, a React/TypeScript frontend without a real build tool, Android code, Python services, Go services, and repeated backend modules. This increases maintenance and deployment risk.
2. **The current Render blueprint is Python-based.** `render.yaml` installs `requirements.txt` and starts `server_3000.py`; it does not run an npm/Vite build. Therefore a Node.js heap-out-of-memory failure in the separately hosted OmniRoute service must be diagnosed in that service's own source/build configuration, not "fixed" by changing FMStar's frontend.
3. **The current primary server is a threaded standard-library HTTP server.** It stores rate-limit counters and task records in process memory. Task history is capped and disappears on restart; multiple instances would not share it.
4. **AI calls are synchronous in the request path.** The bridge can wait on an external provider while the HTTP request remains open. This is not a durable long-running media-generation job architecture.
5. **Fallback is intentionally available.** Local/degraded fallback is covered by tests. The product must clearly label a fallback draft as a draft and never imply that an external AI provider actually generated media when it did not.
6. **GitHub Pages currently uploads the repository root (`path: "."`).** Replace this with an explicit static-site staging directory/allowlist so the published artifact contains only the approved website files and assets. Keep the source repository's layout intact.
7. **The root and nested project contain overlapping files and configurations.** Examples include identical root/backend AI service modules and multiple server/runtime entrypoints. Establish one canonical implementation before deleting or moving anything.
8. **Configuration documentation needs reconciliation.** `.env.example` documents the older `OMNIROUTE_CLOUD_URL` name, while the active bridge and Render blueprint support `OMNIROUTE_BASE_URL`. Keep compatibility where needed, but document one canonical variable.
9. **Existing audit notes are partly stale.** This roadmap supersedes only claims that conflict with the current checked-in files; it does not certify every legacy module as safe or production-ready.
10. **Automated tests exist but are concentrated in one integration test module.** Expand coverage around API contracts, security boundaries, job lifecycle, persistence, provider failures, and deployment smoke tests.

## Target architecture

- **Web client:** canonical `index.html` first; later modularize only after behavior is captured in tests. A single documented API base URL; no secrets in browser code.
- **FMStar API:** one canonical server entrypoint and versioned API contract. Authentication, strict CORS allowlist, input limits, structured errors, request IDs, and health/readiness endpoints.
- **Provider adapter layer:** OmniRoute and direct provider adapters behind one interface, with explicit timeouts, bounded retries, circuit breaking, provider selection, and honest degraded-mode reporting.
- **Job system:** submit long media tasks asynchronously; persist job state outside process memory; support queued/running/succeeded/failed/cancelled states and idempotency.
- **Storage:** object storage for generated media and durable database storage for users, jobs, metadata, and usage. Never rely on a local Render filesystem for durable user assets.
- **Workers:** separate media/AI workers from the web API. Scale workers independently based on queue depth and measured memory/CPU.
- **Observability:** structured logs, metrics for latency/error rate/provider usage, health checks, alerts, and cost tracking.
- **CI/CD:** GitHub Actions validates code and tests; deployment happens only after checks pass. GitHub Actions may build/test artifacts, but it is not runtime RAM and does not replace production hosting resources.
- **OmniRoute:** separately maintained and deployed. Its own build command, Node heap needs, RAM/CPU plan, secrets, and health checks must be reviewed in its own repository/configuration.

## Delivery sequence

### Phase 0 — Stabilize and protect
- Freeze destructive cleanup.
- Confirm the exact Render service names, build commands, start commands, runtime versions, and health-check URLs for FMStar and OmniRoute.
- Verify secrets are configured in the correct service without exposing values.
- Verify the current deployed FMStar health endpoint and a real OmniRoute request.
- Keep the last known-good deployment available for rollback.

**Exit criteria:** both services deploy independently; FMStar health is green; provider smoke test confirms a real OmniRoute response (not a local fallback).

### Phase 1 — Source-of-truth cleanup
- Inventory all entrypoints, duplicate files, and API routes.
- Mark each module as active, legacy, experimental, or removable.
- Establish one canonical server entrypoint and one dependency manifest.
- Reconcile `Dockerfile`, `Procfile`, and `render.yaml` runtime versions and commands.
- Update configuration docs and examples.
- Do not delete legacy copies until imports, workflows, and clients have been migrated and tests prove parity.

**Exit criteria:** one documented production path; no conflicting start commands; legacy components are explicitly tracked.

### Phase 2 — API and security baseline
- Make `index.html` use the documented API base URL without changing its visual design.
- Remove any browser-side secrets and rotate credentials if an actual credential was ever committed.
- Enforce explicit CORS origins; do not reflect arbitrary origins.
- Add authentication/authorization for protected generation and administrative endpoints.
- Bound request sizes, timeouts, concurrency, and per-user rate limits.
- Make fallback responses explicit and machine-readable.

**Exit criteria:** negative security tests pass; no secret values in client assets; API errors and degraded responses are unambiguous.

### Phase 3 — Durable generation pipeline
- Introduce a persistent database-backed job model and queue.
- Move long-running provider/media work to separate workers.
- Store generated media in object storage and return durable URLs.
- Add idempotency, retries with limits, cancellation, and cleanup/retention policies.
- Keep the synchronous lightweight text-preview route only where it is genuinely appropriate.

**Exit criteria:** jobs survive service restarts; multiple API instances see the same state; worker restarts do not lose completed assets.

### Phase 4 — Performance and scaling
- Measure real RAM, CPU, request latency, queue wait, and provider usage under load.
- Profile Python memory and external Node build/runtime memory separately.
- Set capacity targets and autoscaling thresholds based on measurements.
- Scale API, workers, database, and object storage independently.
- Add load tests and budget/cost guardrails.

**Exit criteria:** published load target met with agreed error/latency thresholds and documented cost per workload.

### Phase 5 — Product quality and expansion
- Complete the core text, audio, image, and video flows only where a real provider integration exists.
- Add upload/library/history, preview, export, and failure recovery.
- Connect Android to the same authenticated API rather than maintaining a separate mock backend.
- Add accessibility, mobile QA, localization, and user-facing usage controls.

**Exit criteria:** each advertised feature has an end-to-end test and does not return placeholder media as a successful generation.

## Immediate next actions

1. Obtain the OmniRoute service repository or its build configuration/logs; diagnose the Node heap error there.
2. Run the current FMStar quality workflow and the live bridge smoke test after deployment.
3. Build a route/entrypoint inventory and label legacy modules before changing runtime code.
4. Propose the Pages allowlist as a separate, testable change.
5. Start Phase 1 only after the production baseline is recorded.

## Non-negotiable project rules

- `index.html` remains the canonical main interface.
- FMStar and OmniRoute remain separate services.
- Never commit API keys, passwords, signing keys, or production secrets.
- Never delete a duplicate until its consumers are identified.
- No "successful generation" response for placeholder or fallback-only output.
- No RAM sizing guesses: measure first, then choose a plan.
- Every production change goes through a branch, tests, review, and a reversible deployment.
