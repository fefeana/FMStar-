---
title: FMStar AI Studio
emoji: 🎬
colorFrom: purple
colorTo: blue
sdk: docker
app_port: 3000
pinned: false
---

# FMStar – AI Studio

FMStar is a multilingual creative studio interface with a Python API gateway and an optional read-only MCP gateway.

## Canonical entry points

- UI: `index.html` at the repository root.
- Studio API: `server_3000.py` at the repository root.
- Render deployment: `render.yaml`.
- Hugging Face Spaces: Docker SDK using the root `Dockerfile`.

## Hugging Face Space setup

Create a Docker Space from this repository and deploy the `FMStar--v2` branch. The Space exposes port 3000. The UI detects the `.hf.space` hostname and sends API requests to the same Space origin rather than the Render URL.

Add provider credentials only in the Space Settings → Variables and secrets. Never place API keys in HTML, browser storage, or committed configuration files.

Recommended server variables:
- `OMNIROOT_BASE_URL`
- `OMNIROOT_API_KEY`
- `OMNIROOT_MODEL=gemini-2.5-flash` (text/creative planning only)
- `OMNIROOT_VIDEO_MODEL` (optional explicit model ID; otherwise FMStar selects a model advertised as video-capable by `GET /v1/models`)
- `OMNIROOT_VIDEO_IMAGE_FIELD=image` (override only if the connected OmniRoute build documents a different image-reference field)

MCP is optional on a standalone Space; configure `FMSTAR_MCP_GATEWAY_URL` and `FMSTAR_MCP_GATEWAY_TOKEN` only if a separate gateway is deployed.

## Important limitations

Image-to-video requests on `/api/v1/studio/generate` with `mode=فيديو` and a reference image are routed to OmniRoot `/v1/videos/generations`. OmniRoot is responsible for selecting the connected video provider and handling its provider-level quota/fallback logic. The upstream task is exposed through `GET /api/v1/tasks/{task_id}`. FMStar does not fall back to a still-image FFmpeg animation for a video request. A real result requires an active video-capable model/provider and an OmniRoute build that accepts the configured image field. Audio/music generation remains a separate provider integration.

See `docs/ARCHITECTURE.md` for the deployment contract and `_archive_old_versions/` for preserved legacy variants.
