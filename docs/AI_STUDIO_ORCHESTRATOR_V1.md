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

## Budget behavior

Video requests do not require a per-request owner approval. The operating model is automatic routing through OmniRoute. To guarantee zero spend, configure the OmniRoute API key and routing combo/provider policy to use only free or subscription quota and set its own budget/token limits. Do not rely on model names or a `$0` telemetry estimate alone: OmniRoute documents that cost is an estimate and an unpriced model can also show zero.

Management-only quota/usage endpoints may require a management-scoped key, separate from the normal inference API key. FMStar must not expose management credentials in the browser.

## Explicitly not completed in v1

The following are not claimed as implemented:
- Actual sung vocal generation and music-file storage.
- Actual video generation, long-running job polling, clip download, and MP4 assembly.
- Persistent stage updates after each media provider finishes.
- Authenticated per-user creative memory and task ownership.
- Media decode/codec validation and signed download URLs.

These require provider response contracts, storage configuration, durable stage persistence, and authorization. The current `fmstar_tasks` schema does not yet establish all those fields. They must be added through a reviewed Supabase migration before enabling a full production pipeline.

## Tests

Run:

```bash
npm run test:studio
```

The GitHub Actions workflow `.github/workflows/test-studio.yml` runs the isolated unit tests on relevant pushes and pull requests.
