# FMStar Audio Studio + Full Video Pipeline

This branch introduces an isolated integration layer. It does **not** claim that
video, music, sound effects, or VibeVoice are live until their provider workers
are configured and verified.

## Product layout

The UI groups audio tools in one Audio Studio section:
- Speech and conversations (including Microsoft VibeVoice as an optional TTS provider)
- Music and melodies
- Sound effects
- Mixing and synchronization settings

The video workflow accepts a prompt and an optional reference image, asks the
configured planning model for a scene-by-scene production brief, then submits
the brief and audio plan to a separate video worker.

## VibeVoice adapter contract

Set these server-side environment variables:
- `VIBEVOICE_BASE_URL`: base URL of an FMStar-compatible VibeVoice inference wrapper.
- `VIBEVOICE_API_KEY`: optional bearer token.
- `VIBEVOICE_TTS_PATH`: optional path; defaults to `/v1/audio/speech`.
- `VIBEVOICE_MODEL`: optional model name; defaults to `vibevoice-realtime-0.5b`.
- `VIBEVOICE_DEFAULT_VOICE`, `VIBEVOICE_DEFAULT_LANGUAGE`: optional defaults.

The wrapper must accept JSON with `model`, `input`, `voice`, `language`,
and `response_format`, and return raw audio bytes with an audio MIME type.
This is an FMStar adapter contract, **not a claim that Microsoft's repository
ships an OpenAI-compatible HTTP server**. The official Realtime model is used
for speech, not melodic singing. Its additional language voices are experimental;
Arabic is not listed as a supported language in this adapter.

Speech endpoint: `POST /api/v1/audio/vibevoice/speech`
with `{"text":"...","language":"en","voice":"default"}`.
Status endpoint: `GET /api/v1/audio/status`.

## External video worker contract

Set `FMSTAR_VIDEO_API_URL` to a separate worker endpoint and optionally
`FMSTAR_VIDEO_API_KEY`. Keep GPU/model dependencies off the small FMStar
web service.

The worker receives JSON:
- `prompt`: user's creative brief
- `production_plan`: scene plan returned by the planner
- `reference_image`: optional PNG/JPEG/WebP data URL
- `audio`: speech, music, sound-effect and mix preferences
- `aspect_ratio`, `resolution`, `callback_mode`

It must return JSON with `ok: true`, a `status` and `task_id`. For a completed
job it must also return a `video_url` (HTTPS or a same-origin relative path).
A queued job is not presented as a finished video. FMStar never fabricates a
video URL or an audio file.

## Music and sound effects

Music and SFX remain separate provider capabilities. Configure
`FMSTAR_MUSIC_API_URL` and `FMSTAR_SFX_API_URL` only when real workers exist.
VibeVoice is not wired as a song-generation engine.

## Deployment and safety

- This branch is a review branch and is not connected to the existing Render
  service branch. Do not merge or deploy without explicit approval.
- No existing files are deleted.
- No model weights or GPU dependencies are installed on the FMStar web service.
- The current FFmpeg still-image motion fallback remains degraded output, not
  generative image-to-video.
