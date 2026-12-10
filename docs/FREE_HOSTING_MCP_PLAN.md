# FMStar — Free-tier MCP hosting plan

This document separates the MCP protocol gateway from the AI media-generation backend. A free host can expose the MCP HTTP endpoint, but it does not provide video/music GPU inference or unlimited uptime.

## Existing MCP configuration

The repository already includes:

- `mcp_gateway_server.py`: Python Streamable HTTP gateway.
- `mcp.json`: development-client MCP endpoint definitions.
- `scripts/mcp_remote_smoke.py`: read-only initialize + tools/list checks for selected public MCP servers.
- `scripts/mcp_gateway_live_smoke.py`: deployed gateway health and discovery checks.
- `.github/workflows/mcp-gateway-ci.yml` and `mcp-remote-smoke.yml`: test workflows.

The gateway currently exposes documentation/developer upstreams (Context7, Microsoft Learn, Cloudflare Docs, DeepWiki, 21st, Google Developer Knowledge) and read-only OmniRoute diagnostics. It is not the OmniRoot generation gateway.

## Candidate free hosting layers

| Layer | Candidate | Suitable role | Important limit |
|---|---|---|---|
| Static UI | GitHub Pages or Cloudflare Pages | Serve root `index.html` and static assets | Cannot run the Python API or MCP process |
| MCP HTTP gateway | Existing Render free web service | Host `mcp_gateway_server.py` for development/testing | Free web services sleep after 15 minutes idle and can take about a minute to wake |
| Edge MCP adapter (optional) | Cloudflare Workers Free | Lightweight HTTP routing/auth/rate-limit adapter in front of an existing gateway | 100,000 requests/day, 10 ms CPU per invocation, 128 MB memory; not a fit for heavy inference |
| Main API | Existing Render Python web service | FMStar API and provider orchestration | Free instance cold starts and ephemeral local filesystem |
| Media generation | External provider APIs / separately provisioned workers | Video, voice, music, and image generation | Provider quotas, GPU availability, and pricing apply; MCP hosting does not supply compute |

Official platform references:
- Render free instances: https://render.com/docs/free
- Cloudflare Workers limits: https://developers.cloudflare.com/workers/platform/limits/
- Render web services: https://render.com/docs/web-services

## Recommended low-cost topology

1. Keep the current FMStar Python API and the MCP gateway as separate services/processes.
2. Use Render Free for the MCP gateway during development only; do not promise always-on latency.
3. Keep the UI static on GitHub Pages or Cloudflare Pages if its API base URL is configured safely.
4. Consider Cloudflare Workers only as a small edge adapter (authentication, request validation, rate limiting, routing). Do not port the Python MCP gateway blindly or use Workers as the video-generation runtime.
5. Keep all provider keys in the hosting platform's secret environment settings. Never place them in `mcp.json`, frontend JavaScript, committed YAML, or ZIP archives.
6. Use a persistent database/object store for user data and generated media; never rely on a Render free service's local filesystem for durable files.

## Activation checklist

- Confirm the intended Render workspace and the existing `FMStar-MCP-Gateway` service.
- Verify its actual start command, health URL, branch, and environment variable names against this repository.
- Confirm the gateway's deployed URL matches the URL used by the CI smoke test.
- Run unit tests and read-only live smoke tests.
- Confirm that public upstreams respond to initialize and tools/list; a configured URL alone is not proof of connectivity.
- Add any additional MCP upstream only after checking its official endpoint, authentication method, transport, tool schema, and usage limits.
- Do not add OmniRoot to the MCP allowlist until its official API/MCP contract is verified.

## Security boundary

The current gateway is intentionally read-only for documentation and OmniRoute diagnostics. Preserve that default. Any future generation/write tools require authentication, per-user authorization, strict schemas, rate limits, request-size limits, audit logs, and provider-side quota controls.
