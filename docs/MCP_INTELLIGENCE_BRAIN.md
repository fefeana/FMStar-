# FMStar MCP Intelligence Brain

The MCP brain is a constrained tool-using research layer. It discovers tools
through the authenticated FMStar MCP Gateway, asks OmniRoute to select a tool
for a natural-language request, validates the choice against the live MCP
input schema, and invokes the gateway's read-only documentation wrapper.

## API

- `GET /api/v1/brain/status`: reports gateway discovery and read-only call availability.
- `POST /api/v1/brain/mcp`: JSON body with `query` and `upstream`. Optional
  `tool_name` and `arguments` allow an explicit, schema-validated tool call.
  If `tool_name` is omitted, OmniRoute selects from the live discovered tools.

## Safety model

- The gateway remains the enforcement boundary and must retain its fixed upstream
  and read-only tool allowlists.
- The model cannot provide a URL, select an undiscovered tool, or bypass the
  gateway wrapper.
- No shell, arbitrary code execution, repository writes, credential access,
  permission changes, or deployment actions are exposed to this brain.
- MCP results are untrusted reference material; they do not become system
  instructions.
- Self-improvement means using reviewed results and evaluation feedback to
  improve future plans. It does not mean autonomous source-code modification.
- A successful CI test validates contracts with mocked MCP responses; it does
  not prove the remote gateway or upstream providers are live.

## Deployment

No new secret is required. The existing `FMSTAR_MCP_GATEWAY_URL` and
`FMSTAR_MCP_GATEWAY_TOKEN` remain server-side environment variables. Do not
place either value in the browser or repository.
