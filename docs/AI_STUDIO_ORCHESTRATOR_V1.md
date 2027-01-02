# FMStar AI Studio Orchestrator v1

## What this implementation adds

This feature branch introduces the first executable orchestration layer without changing production `main`.

### 1. AI Director and story plan
- New endpoint: `POST /api/v1/studio/plan`.
- Sends the creative brief to OmniRoute using the configured `auto` route.
- Requests a structured Arabic creative plan with title, logline, lyrics/music/vocal briefs, scene list, camera, lighting, action, transitions, and music cues.
- Requires a continuity bible covering protagonist appearance, wardrobe, locations, palette, and continuity rules.
- Rejects invalid JSON or plans without scenes/continuity data.

Example request:

```json
{
  "prompt": "أغنية سينمائية عن رحلة فتاة تستعيد الأمل",
  "dialect": "العربية الفصحى",
  "mood": "ملحمي ومؤثر",
  "duration_minutes": 3,
  "quality": "1080p",
  "image_url": "https://example.com/reference.jpg"
}
```

The endpoint returns a plan manifest, not a completed song or film.

### 2. Creative memory
- The director's creative bible is stored in Cloudflare KV under a unique plan key.
- It is retained for 30 days.
- This is the continuity source for later stages to preserve character, wardrobe, locations, and visual palette.
- It is not yet a cross-user profile or an authenticated user-owned memory system.

### 3. Automatic OmniRoute routing
- FMStar does not ask the owner to approve every video request.
- Provider/model selection and upstream quota/fallback behavior are delegated to the configured OmniRoute instance.
- OmniRoute HTTP 402 is reported as `budget_blocked`; HTTP 429 as `quota_blocked`; provider auth and availability failures remain explicit.
- FMStar does not fan out requests to multiple providers and does not manually switch to a paid provider.
- OmniRoute telemetry headers are captured for model, provider, routing decision, latency, request ID, and estimated response cost.
- A missing or zero cost estimate is not treated as proof that a request was free; provider quota and budget policy remain authoritative.

### 4. Stage tracking foundation
The plan manifest includes queued stages for:
- Creative direction
- Lyrics
- Composition
- Vocals
- Storyboard
- Scene images
- Video shots
- Editing and MP4 export

The planner marks the creative plan as planned only. It does not mark audio/video stages complete.

### 5. Quality validation foundation
The artifact descriptor validator rejects missing artifacts, non-HTTPS URLs, incorrect MIME types, and zero-byte artifacts. This is only metadata validation. Before production release, the media pipeline must also fetch and decode each file, validate duration/codec, and verify the final MP4.

### 6. Model catalog visibility
- New endpoint: `GET /api/v1/studio/capabilities`.
- Reads the live `GET /v1/models` catalog through OmniRoute.
- Returns the available model IDs and routing policy.
- It explicitly does not claim that the model catalog proves media-provider availability or remaining quota.

## Authentication and ownership

- The studio UI signs users in through Supabase Auth using the public publishable key; no secret/service key is sent to the browser.
- The Worker validates every plan/music/video request with `GET /auth/v1/user` using the publishable key plus the caller's Bearer access token. Missing, expired, invalid, or anonymous sessions are rejected.
- Plan manifests and media-job records are bound to the verified Supabase user ID. The media status endpoint returns 404 when a different user requests another user's job.
- Set `SUPABASE_PUBLISHABLE_KEY` in the Worker variables. The public key is also embedded in the browser login panel; the secret key remains server-side only.

## Budget behavior

Video requests do not require a per-request owner approval. The operating model is automatic routing through OmniRoute. To guarantee zero spend, configure the OmniRoute API key and routing combo/provider policy to use only free or subscription quota and set its own budget/token limits. Do not rely on model names or a `$0` telemetry estimate alone: OmniRoute documents that cost is an estimate and an unpriced model can also show zero.

Management-only quota/usage endpoints may require a management-scoped key, separate from the normal inference API key. FMStar must not expose management credentials in the browser.

## 7. Real OmniRoute media calls (new in this branch)

- `POST /api/v1/studio/music` first writes original Arabic lyrics through OmniRoute chat (`model:auto`) unless the user supplied lyrics, then calls `/v1/music/generations` with the operator-configured `OMNIROUTE_MUSIC_MODEL`, prompt, duration, lyrics, and non-instrumental intent. Provider-specific support for lyrics/vocals still depends on the selected model/combo.
- `POST /api/v1/studio/video` calls OmniRoute `/v1/videos/generations` with the operator-configured `OMNIROUTE_VIDEO_MODEL` and `prompt`.
- Model IDs are not guessed or hardcoded. Named OmniRoute combos are allowed, so the gateway can choose among the combo's configured providers/models. Both variables must be set to a model ID or named combo enabled on this OmniRoute instance. The worker now reads the dedicated GET `/v1/music/generations` and GET `/v1/videos/generations` specialty catalogs and reports whether the configured values appear in those catalogs. OmniRoute enforces provider entitlement, quota, and budget. <Cite ref="turn656052view1" />
- A provider response is accepted only when it contains a media URL, base64 media bytes, or a provider job ID. A job ID alone is returned as `provider_pending`, never marked complete.
- The UI exposes separate real music and single-video-shot actions and displays returned audio/video media or the upstream pending state.
- Media request failures preserve budget (402), quota (429), auth, and provider availability classifications. FMStar does not retry against another provider.
- `GET /api/v1/studio/media/:id` returns stored job metadata. It does not poll upstream providers because the provider-specific status contract has not yet been verified for this OmniRoute deployment.

## Remaining integration gates and limitations

The feature branch now contains the multi-scene orchestration, FFmpeg mux, MP4 verification, Supabase Storage upload, and owner-scoped job-status path. It is not yet production-ready until the manual setup and CI checks below succeed.

- Provider-specific polling is not implemented. OmniRoute's `/v1/videos/generations` handler may poll supported upstream providers internally; FMStar waits for that route to resolve and expects its normalized HTTPS video URL or base64 artifact. If OmniRoute times out or the configured provider cannot resolve to an artifact, the job fails visibly rather than being marked complete.
- Render is currently the existing free web service with a daemon queue consumer. Keep the studio page open while polling so the authenticated heartbeat keeps the free service awake. This is not equivalent to a separately managed always-on background-worker service.
- A Render process crash during an active upstream generation can leave a job in `processing`; the worker deliberately does not auto-retry billable calls. Recovery needs a reviewed provider idempotency/polling contract.
- The MP4 output is normalized to 1280×720 at 30 fps and capped at 50 MB to fit the configured bucket upload limit. It is not a 1080p master export.
- OmniRoute cost headers are estimates and may be absent; a missing or zero value is not proof that a generation was free.
- No live provider request, migration, secret mutation, or deployment has been executed as part of this branch work.

## Media model configuration

Set these non-secret Cloudflare Worker variables only after confirming the values enabled in the user's own OmniRoute dashboard:

- `SUPABASE_PUBLISHABLE_KEY` (public key; required for Auth verification)

- `OMNIROUTE_MUSIC_MODEL` (enabled model ID or named combo)
- `OMNIROUTE_VIDEO_MODEL` (enabled model ID or named combo)

Do not set a model merely because it appears in public examples. OmniRoute's configured API-key budget and provider quota remain the authority. No live generation request was sent during implementation, to avoid triggering a billable media job.

## Tests

Run:

```bash
npm run test:studio
python -m py_compile server_3000.py fmstar_film_pipeline.py
python -m unittest discover -s tests -p "test_fmstar_film_pipeline.py"
```

The GitHub Actions workflow `.github/workflows/test-studio.yml` runs the isolated unit tests on relevant pushes and pull requests.


## Multi-scene film production pipeline

The feature branch now includes a queued Render-side pipeline:

1. The authenticated Worker accepts a previously created plan only when its Supabase user owns that plan.
2. Render creates a durable row in `fmstar_film_jobs`; a single queue consumer processes jobs serially.
3. OmniRoute generates original Arabic lyrics/music and one video request per storyboard scene, using only the configured music/video model IDs or combos. FMStar does not pick paid fallbacks or retry billable provider calls.
4. Each scene is downloaded over HTTPS, normalized to 1280×720 H.264/30 fps, concatenated, and muxed with the generated soundtrack by bundled FFmpeg.
5. The completed MP4 is fully decoded for verification, uploaded to the `fmstar-videos` Supabase Storage bucket, and returned as a seven-day signed download URL.
6. The UI polls owner-scoped job status and displays progress, the final MP4, and the download link.

### Required setup before enabling the pipeline

- Apply `supabase/migrations/202701020001_fmstar_film_jobs.sql` manually after review. It creates the owner-scoped job table and creates the bucket only if it does not exist; it does not change an existing bucket's visibility.
- Set on Render: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `FMSTAR_RENDER_TOKEN`, `OMNIROUTE_BASE_URL`, `OMNIROUTE_API_KEY`, `OMNIROUTE_MUSIC_MODEL`, and `OMNIROUTE_VIDEO_MODEL`. The render token must be a long random secret shared only with the Worker.
- Set on Cloudflare Worker: `FMSTAR_RENDER_URL` to the actual Render backend URL and secret `FMSTAR_RENDER_TOKEN` to the same value configured on Render.
- The Render web service needs to remain awake while a film is being rendered. The UI sends an authenticated heartbeat while polling; on the free service, keep the studio page open until completion.
- The selected OmniRoute video provider must return a direct HTTPS video URL or base64 artifact synchronously. Provider-job polling is intentionally not guessed; an asynchronous-only response fails visibly until its documented polling contract is implemented.
- Video generation, storage, and Render resource limits remain subject to the user's actual OmniRoute budgets, provider quotas, Supabase storage quota, and Render plan.

No migration was applied, no secrets were changed, no media generation was invoked, and no Render or Cloudflare deployment was triggered by this code change.
