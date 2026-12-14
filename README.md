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
- `OMNIROOT_MODEL=gemini-2.5-flash`

MCP is optional on a standalone Space; configure `FMSTAR_MCP_GATEWAY_URL` and `FMSTAR_MCP_GATEWAY_TOKEN` only if a separate gateway is deployed.

## Important limitations

A running Space does not itself provide generative video or audio models. Actual media generation requires a configured provider or worker. The local FFmpeg fallback can create a simple motion MP4 from a still image; it is not generative image-to-video and does not synthesize audio.

See `docs/ARCHITECTURE.md` for the deployment contract, `docs/AUDIO_VIDEO_STUDIO.md` for the Audio Studio and external video-worker contracts, and `_archive_old_versions/` for preserved legacy variants.
