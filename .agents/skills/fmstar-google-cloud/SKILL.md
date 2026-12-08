---
name: fmstar-google-cloud
description: Use official Google Cloud documentation and selected Google Agent Skills when implementing Google Cloud, Firebase, Gemini, Cloud Storage, or Text-to-Speech features in FMStar.
---

# Google Cloud skills workflow

- Use Google Developer Knowledge MCP at `https://developerknowledge.googleapis.com/mcp` for authoritative Google documentation when authenticated.
- Install only selected official skills from `google/skills`; do not install the entire catalog by default.
- Recommended starting point: `npx skills add google/skills --skill retrieving-developer-knowledge`.
- For Cloud Storage, IAM, or architecture work, inspect the current official skill catalog and select the narrowest matching skill.
- Keep Google credentials outside Git. Prefer workload identity or Application Default Credentials where appropriate; otherwise use a restricted API key or service account managed by the deployment platform.
- Treat Cloud Storage uploads and Google Text-to-Speech as optional integrations; validate quotas, billing, region, and IAM before enabling them.
- Do not create buckets, enable billable APIs, or deploy cloud resources without explicit approval.
