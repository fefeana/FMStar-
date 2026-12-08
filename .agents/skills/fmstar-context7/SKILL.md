---
name: fmstar-context7
description: Use Context7 to retrieve current, version-aware documentation before changing dependencies, APIs, or framework integrations in FMStar.
---

# Context7 documentation workflow

- Use the Context7 MCP server at `https://mcp.context7.com/mcp` when the client is authenticated and connected.
- Resolve the exact library ID before querying its documentation.
- Ask focused questions about the installed version and the exact API surface being changed.
- Prefer short excerpts and retrieve full pages only when necessary.
- If Context7 is unavailable, use the official project documentation and state that Context7 was not connected.
- Never invent package versions, endpoints, or API methods.
