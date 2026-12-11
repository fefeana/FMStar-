# FMStar v2 deployment and directory contract

## Canonical version

- Repository: `fefeana/FMStar-`
- Development branch: `FMStar--v2`
- Production UI entry point: repository-root `index.html`
- Canonical application server: repository-root `server_3000.py`
- Render, Docker, and Procfile must start that same server implementation.
- `backend/server_3000.py` remains a compatibility wrapper only.

## API routing

The root server implements the existing studio endpoints, including:

- `POST /api/v1/studio/generate`
- `POST /api/v1/bridge/run`
- `GET /api/v1/health`
- `GET /api/v1/bridge/status`
- `GET /api/v1/mcp/registry`
- `POST /api/v1/mcp/call`

Do not create a parallel API implementation in `backend/main.py`. The old FastAPI prototype is retained in `_archive_old_versions/`.

## Hosting

- GitHub Pages publishes the root static site from `main`; changes on `FMStar--v2` do not publish Pages unless its workflow/branch configuration is deliberately changed.
- Render runs the canonical Python server and a separate MCP gateway service, each with its own health check.
- The Render blueprint uses Render's assigned `PORT`; do not hardcode a port in service environment variables.
- Render free services may sleep when idle; first requests can be delayed.

## CORS and browser security

Only explicitly configured origins are returned in CORS responses. Configure `ALLOWED_ORIGINS` as a comma-separated list, or use `ALLOWED_ORIGIN` for one additional origin. Localhost HTTP origins are permitted for development only. Unknown remote origins receive no permissive fallback.

No secret belongs in `index.html`, browser storage, or committed JSON. OmniRoot, OmniRoute, MCP, and gateway credentials belong in Render environment variables.

## MCP gateway

The main service calls the public TLS endpoint `https://fmstar-mcp-gateway.onrender.com/mcp`. The gateway is a separate free web service, so it is reached over its public HTTPS URL rather than a private-network hostname (Render free web services cannot receive private-network requests). The `fmstar-mcp-shared` Render environment group generates one random `FMSTAR_MCP_GATEWAY_TOKEN` and shares it with both services; the gateway requires the matching bearer token.

The gateway provides fixed upstreams, bounded request/response sizes, rate limiting, and an explicit read-only tool allowlist. Context7, Microsoft Learn, Cloudflare Docs, DeepWiki, and selected OmniRoute tools have allowlisted calls. 21st.dev and Google Developer Knowledge are discovery-only until individual read-only tool names and schemas are reviewed and allowlisted. Discovery does not mean a provider has been tested or is continuously available.

## Safe archive policy

Superseded files are moved to `_archive_old_versions/` with their exact Git blob contents retained. Alternate frontends and directories whose use is not yet proven are left in place and documented rather than moved speculatively.
