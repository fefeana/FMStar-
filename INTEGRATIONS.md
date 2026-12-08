# FMStar Integrations

This file records optional developer integrations. It does not imply that remote services have been authenticated or tested.

## MCP servers

The project-level `mcp.json` contains these remote endpoints:
- Context7: `https://mcp.context7.com/mcp`
- 21st.dev: `https://21st.dev/api/mcp`
- Google Developer Knowledge: `https://developerknowledge.googleapis.com/mcp`

Context7 and 21st support remote MCP authentication according to the chosen client. Google Developer Knowledge requires a Google Developer Knowledge API key or supported OAuth flow. Configure credentials in the local client, never in this repository.

Existing local servers:
- GitHub MCP: requires a locally supplied GitHub token.
- Supabase MCP: requires project URL and an appropriately scoped key. Do not use a service-role key unless the exact operation requires it.

See `.claude/skills/unlazy-safe/memory/mcp-registry.md` for the registry.

## Agent Skills

The repository includes project-specific skills under `.agents/skills/`:
- `fmstar-context7`
- `fmstar-21st-ui`
- `fmstar-google-cloud`
- `fmstar-strix-security`

Install selected official Google skills when needed:
```bash
npx skills add google/skills --skill retrieving-developer-knowledge
```

Install the 21st.dev helper skill in the local agent environment when supported:
```bash
npx @21st-dev/cli install-skill
```

## Strix

Strix is a local, optional security assessment tool. It needs Docker and a separately configured model API key. It is not part of the deployed FMStar runtime and is not automatically run in CI.

## Google Cloud Python extras

Install only if a task actually uses `backend/gcp_skills.py`:
```bash
pip install -r requirements-gcp.txt
```
