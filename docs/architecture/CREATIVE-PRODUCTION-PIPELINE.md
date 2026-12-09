# FMStar Creative Production Pipeline

## Product rule

FMStar keeps one user-facing studio page: the repository-root `index.html`.
The user chooses Video, Poetry, or Song and describes an idea. The user does not need to select model vendors.

## Request flow

`index.html` -> `POST /api/generate` -> FMStar backend -> OmniRoot-compatible chat endpoint -> typed creative draft.

The backend reads server-only environment variables in this order:

- `OMNIROOT_BASE_URL`, then legacy `OMNIROUTE_BASE_URL` / `OMNIROUTE_CLOUD_URL`
- `OMNIROOT_API_KEY`, then legacy `OMNIROUTE_API_KEY`
- `OMNIROOT_MODEL`, then legacy `OMNIROUTE_MODEL`

Never put these values in HTML, browser storage, Git, or client-visible configuration.

## First production modes

### Poetry

OmniRoot creates original Arabic poetry text. A real spoken-word audio file requires a separately configured text-to-speech provider and valid voice profile. No placeholder MP3 is considered a successful output.

### Song

OmniRoot creates original lyrics and a musical arrangement brief. A finished song requires a real music-generation/audio provider. The local Web Audio radio demo is ambience only and must not be represented as generated music.

### Video

OmniRoot creates a production package: concept, script, scene list, durations, visual descriptions, camera/action directions, dialogue, sound design, and per-scene generation prompts. This is a pre-production artifact, not an MP4.

A real video file requires a separately selected and configured video-generation provider. After a provider returns a real video asset, a media delivery stage may use Cloudflare Stream or a suitable open-source/self-hosted alternative for upload, encoding, playback, and delivery. Stream is not a video-generation model.

## Reliability and honesty

- If OmniRoot is not configured or fails, the main generator returns an error; it must not invent successful content.
- A degraded local fallback is diagnostic only and is not counted as a completed generation.
- Media URLs must point to files actually created by a provider; demo URLs and empty MP3 files are not valid production outputs.
- Use bounded timeouts, rate limits, idempotency, job status, and provider-specific retries.
- Never start paid generation until the user has seen and accepted the cost.
- Prefer free/open-source options first, but verify commercial-use licenses, limits, availability, privacy, and service continuity.

## MCP and distributed resources

MCP servers are tool adapters, not automatically compute hosts. A server can host a workload only if its operator explicitly offers runtime, CPU/GPU, memory, storage, and suitable uptime under terms that permit FMStar's use. Register and test tools individually; do not connect thousands of servers at once.

## Deployment boundary

Code changes on `FMStar--v2` do not deploy to the current Render service while it tracks `main`. Changing that service's branch requires the user's explicit approval. No paid service, database migration, or production deployment is authorized by this document.
