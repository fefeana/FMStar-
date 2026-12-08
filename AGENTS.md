# FMStar Agent Instructions

## Source of truth
- The root `index.html` is the approved primary Studio interface. Preserve its structure and existing behavior unless the task explicitly requires a functional change.
- The active implementation branch is `FMStar--v2`. Never push these changes to `main` or merge automatically.
- Keep the existing Python backend and deployment path stable. Do not introduce a framework migration without a measured technical reason.

## Engineering rules
- Prefer small, reversible changes and one authoritative implementation per feature.
- No duplicated services, parallel UI copies, speculative endpoints, or fake success responses.
- Never commit API keys, OAuth tokens, service-account JSON, private keys, or generated credentials.
- Keep optional integrations optional. MCP URLs in `mcp.json` are configuration references, not proof of live connectivity.
- Use SSE for server-to-client progress when appropriate; choose other protocols based on measured requirements.
- Before adding dependencies, inspect whether an existing dependency already solves the task.

## UI direction
- Keep the Arabic RTL Star FM identity and the current page composition.
- Use responsive 3D glassmorphism, layered gradients, subtle depth, readable contrast, keyboard focus, and reduced-motion support.
- Avoid heavy 3D libraries for decorative depth; prefer CSS transforms and GPU-friendly effects.

## Verification
- Run syntax/JSON validation and the relevant tests after changes.
- Report what was actually tested and what still requires local credentials, Docker, or deployment access.
