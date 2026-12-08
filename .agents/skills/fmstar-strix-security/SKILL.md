---
name: fmstar-strix-security
description: Use Strix for authorized, scoped security assessments of FMStar source code or an explicitly approved staging target.
---

# Strix security workflow

- Strix is an optional local security-testing CLI, not a production runtime dependency or an MCP server in this project.
- Prerequisites: Docker running, Strix installed, and an LLM provider key supplied through local environment variables.
- For source review, target a local working tree first. Use non-interactive mode and set an explicit maximum budget.
- Do not scan production, third-party, or public targets unless the user explicitly authorizes the exact target and scope.
- Never place `LLM_API_KEY` or other credentials in repository files or CI logs.
- Review findings manually; distinguish confirmed vulnerabilities from hypotheses and false positives.
- Do not run automatic exploitation, destructive tests, or automatic fixes without approval.
- Official installation: `pipx install strix-agent` or the instructions at `https://github.com/usestrix/strix`.
