# FMStar AI Studio — Zero-Budget Production Policy

**Status:** Proposed operating policy  
**Target architecture:** GitHub Pages → Cloudflare Worker → OmniRoute → configured AI providers  
**Budget mode:** Zero paid usage by default

## 1. Product promise

FMStar is an AI music-and-cinema studio. A user provides an idea, optional image, language/dialect, mood, and desired duration. FMStar coordinates a production pipeline:

1. Original lyrics and creative brief.
2. Composition plan (genre, tempo, mood, instrumentation).
3. Music and vocal generation through a real audio-capable provider.
4. Director's treatment, storyboard, shot list, and continuity guide.
5. Image and video shot generation through real media-capable providers.
6. Assembly, audio/video synchronization, subtitles, and export.
7. A real downloadable deliverable with provenance and actual task status.

Text generation alone is not a completed song. A storyboard is not a video. A provider URL is not a verified downloadable MP4. FMStar must never label a stage complete until its output has been received and validated.

## 2. OmniRoute is the gateway, not a free compute grant

- Route model requests through the configured OmniRoute base URL and its compatible API.
- OmniRoute is the routing/control plane. It does not itself donate a universal token balance or guarantee that every connected provider is free.
- Free quotas belong to individual third-party providers/accounts. Their limits, eligibility, regions, model availability, and terms can change.
- Treat any aggregate token figure as an estimate across provider free tiers, not as a personal daily allowance or a guaranteed quota.
- At startup and periodically, inspect the live model catalog and provider health. Never hard-code a model as available just because it appeared in an old catalog.
- Before enabling image, music, speech, or video routes, verify that the deployed OmniRoute version actually exposes the relevant endpoint and that at least one configured provider supports the required capability. Current OmniRoute API documentation lists separate image, music, video, and speech endpoints, but endpoint presence does not prove a provider is configured or free.

## 3. Zero-budget routing rules

1. **Paid routes disabled by default.** No paid provider, credit card, paid fallback, or automatic upgrade may be used without explicit owner approval.
2. **Free-first selection.** Prefer a genuinely free model/provider with enough remaining quota for the current stage.
3. **Cost ceiling = $0.00.** If a provider cannot be verified as free for this request, stop that stage and report BUDGET_BLOCKED; do not silently switch to a paid route.
4. **Quota-aware fallback.** Retry another eligible free provider only when it supports the same capability and output contract. Do not fallback from music generation to text and call it a song.
5. **Bounded retries.** Use short timeouts, at most two retries per provider, exponential backoff, and a small provider fallback list to avoid loops and quota waste.
6. **Token discipline.** Use concise prompts, reuse approved creative briefs, cap context/output lengths, and cache reusable text results by normalized prompt + model + version.
7. **No speculative fan-out.** Do not send the same generation to many providers in parallel; it multiplies quota consumption.
8. **User confirmation for expensive stages.** Even in zero-budget mode, show estimated provider cost and quota status before any non-zero-cost operation.

## 4. Production pipeline and stage contracts

Each stage is a durable task with an explicit input, provider, output schema, status, timestamps, and error reason.

| Stage | Required real output | Success condition |
|---|---|---|
| Lyrics | Structured original lyrics | Non-empty lyrics with sections |
| Composition | Composition metadata or generated audio | Valid audio artifact or documented composition plan |
| Vocal | Vocal/audio artifact | Valid audio file, duration and MIME checked |
| Storyboard | Scene list with shot prompts | Every scene has order, duration, continuity notes |
| Images | Image artifacts | Every referenced image URL is reachable and valid |
| Video shots | Video artifacts | Every clip is reachable, decodable, and has expected duration |
| Edit/export | Final MP4 (+ audio/subtitles where requested) | MP4 is downloadable, non-empty, and passes media validation |

A stage may be marked planned, blocked, or failed; never mark it done merely because an upstream request returned HTTP 200/202.

## 5. Honest status model

Use these states consistently:

- queued: accepted and waiting.
- processing: provider work is running.
- planned: creative plan exists, but media has not been generated.
- blocked: required provider, quota, secret, or capability is unavailable.
- budget_blocked: the only available route may incur a charge.
- failed: provider or validation failed; preserve a safe diagnostic.
- done: the required artifact exists and has passed validation.

Expose stage-level progress, provider/model names where safe, timestamps, retry count, and a user-readable error. Never expose API keys or full provider responses that may contain secrets.

## 6. Architecture responsibilities

- **Frontend (index.html):** one simple studio interface; idea/image input, language, mood, quality, duration, progress, approval checkpoints, and download links. No provider credentials in browser code.
- **Cloudflare Worker:** request validation, authentication/authorization, rate limits, task creation, provider orchestration, and status responses. Keep requests short; do not perform long video rendering inside a Worker request.
- **Supabase:** durable task and stage records, ownership, status, artifact metadata, and audit events. Secret key stays server-side only.
- **OmniRoute:** model discovery, model/provider routing, quota-aware selection where configured, and text/media API calls only for capabilities actually supported by the deployed instance.
- **Media renderer:** a separately provisioned background/compute service for downloading, transcoding, muxing, subtitles, and final MP4 validation. Do not assume Cloudflare Worker is a full video-rendering machine.
- **Object storage:** store artifacts with scoped access and expiring download links where possible. Persist artifact metadata, not large media blobs in task rows.

## 7. Reliability and security requirements

- A /health response reports process liveness only. Add separate dependency checks for Supabase and OmniRoute; do not report a dependency as healthy merely because its environment variable exists.
- Verify Supabase credentials against the exact project URL using a real table endpoint. For new sb_secret_* keys, send the key in the apikey header only; it is not a JWT and must not be treated as Authorization: Bearer.
- Keep Supabase secret keys and OmniRoute credentials in Cloudflare secrets, never in Git, frontend code, logs, or test artifacts.
- A Supabase secret key bypasses RLS. Before using it, authenticate the user at the Worker and enforce task ownership on every read, update, and download operation.
- Do not accept a client-supplied user_id as proof of identity.
- Apply per-IP and per-user rate limits, request-size limits, JSON validation, timeouts, and bounded retries.
- Return actionable status codes: 400 invalid input, 401/403 auth failure, 413 oversized body, 429 throttled, 503 dependency unavailable, 502 provider failure.
- Sanitize errors before returning them. Keep correlation IDs and safe provider status codes, not secrets or raw credential-bearing payloads.

## 8. Why the current generation path can fail

The last recorded production probe (2027-01-02 03:48:12 UTC) showed:
- GET /health returned HTTP 200.
- POST /api/v1/studio/generate returned Supabase HTTP 401: Invalid API key.
- The GitHub Actions direct Supabase check reported that SUPABASE_SERVICE_KEY was not configured in GitHub Actions.
- No task_id was returned.

This means the Worker process was reachable, but task creation could not authenticate to Supabase. The current supabaseHeaders() code correctly sends a new sb_secret_* key through apikey only. Therefore the remaining likely causes are a missing, stale, mistyped, revoked, or wrong-project Cloudflare secret, or a deployed Worker version that has not picked up the intended secret. A boolean supabase_key: true health field proves only that a value exists, not that Supabase accepts it.

The current Worker also has important product gaps:
- The song path currently asks OmniRoute for lyrics/text; it does not generate a melody, arrangement, or sung audio.
- The video path calls HF_SPACE_URL, which is currently configured as a placeholder; it cannot produce a real video until a real provider URL and contract are configured.
- A completed text task stores claude_preview; this is not an audio or video deliverable.
- The current rate limiter is IP-based and KV-backed; it is not user-aware.
- The current status endpoint does not enforce task ownership. This must be fixed before exposing private tasks or media.

## 9. Safe recovery sequence

1. Confirm the Cloudflare Worker is deployed from the intended Git SHA.
2. In Cloudflare, replace SUPABASE_SERVICE_KEY with the active sb_secret_* key copied from the same Supabase project referenced by SUPABASE_URL. Do not paste the secret into GitHub issues, chat, or source files.
3. Trigger a deployment/rebuild so the Worker loads the updated secret.
4. Run a backend-only Supabase table probe using apikey: sb_secret_... against /rest/v1/fmstar_tasks?select=id&limit=1; never print the key.
5. Add a dependency health result that distinguishes configured from authenticated.
6. Require the generation smoke test to receive HTTP 202 plus a real task_id, then poll until a terminal state. A 202 alone is acceptance, not generation success.
7. Add tests for invalid JSON, oversized body, rate limit, Supabase 401/503, OmniRoute timeout/429, missing media capability, and false-success prevention.
8. Do not deploy media stages until real free provider routes, output schemas, storage, and artifact validation are configured.

## 10. Release gates

A release is not production-ready until all applicable checks pass:

- [ ] Supabase authentication succeeds against the intended project.
- [ ] Task ownership is enforced on create/read/update/download.
- [ ] OmniRoute health and model catalog are reachable from the Worker.
- [ ] Every enabled stage has a verified provider and capability.
- [ ] Paid routes are disabled in zero-budget mode.
- [ ] Provider quota exhaustion returns a clear blocked state, not a fake fallback.
- [ ] A real audio artifact is generated and validated before calling a song complete.
- [ ] A real MP4 is generated, downloaded, and media-validated before calling a film complete.
- [ ] Worker, database, and media-renderer tests pass.
- [ ] No secrets appear in source, logs, CI artifacts, or frontend assets.

**Guiding principle:** Build the full studio architecture now, activate only the real capabilities available for free, and unlock higher-cost production only after the project earns revenue or the owner explicitly approves a budget.
