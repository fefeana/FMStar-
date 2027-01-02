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

## Explicitly not completed in v1

The following are not claimed as implemented:
- Durable storage/download of media bytes or external media URLs; the current music base64 response is delivered once to the browser.
- Provider-specific long-running job polling and recovery for pending video/music jobs.
- Multi-shot video generation, clip download, audio/video muxing, and final MP4 assembly.
- Persistent stage updates after each media provider finishes.
- Durable stage/task records for the full production pipeline. Current plan and media-job ownership checks are implemented, but legacy task routes and every pipeline stage are not yet owner-scoped.
- Media decode/codec validation and signed download URLs.

These require provider response contracts, storage configuration, durable stage persistence, and authorization. The current `fmstar_tasks` schema does not yet establish all those fields. They must be added through a reviewed Supabase migration before enabling a full production pipeline.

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
```

The GitHub Actions workflow `.github/workflows/test-studio.yml` runs the isolated unit tests on relevant pushes and pull requests.
