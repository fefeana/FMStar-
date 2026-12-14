# FMStar Private Control Center

## Purpose
The standalone `control-center.html` page provides a mobile-friendly private status view and a support-chat window. It does not replace or modify the existing Studio UI.

## Enablement
1. Deploy the backend code only after reviewing and merging the pull request.
2. In the Render service environment, set `FMSTAR_CONTROL_TOKEN` to a cryptographically random secret of at least 32 characters.
3. Keep the token only in Render's environment settings. Never commit it, put it in GitHub Pages, or share it in support messages.
4. Open the GitHub Pages path `/FMStar-/control-center.html` after the Pages workflow publishes the branch/commit.
5. Enter the token in the page. It is held in page memory for the current tab and is not written to localStorage or cookies. End the session when finished.

If the environment variable is missing or shorter than 32 characters, the API fails closed with HTTP 503. Incorrect tokens receive HTTP 401.

## API
- `GET /api/v1/control/status`: token-protected service/provider configuration status. It does not return secret values.
- `POST /api/v1/control/chat`: token-protected support prompt, limited to 2,500 characters and 10 support messages per minute per observed peer address. Authentication attempts are separately limited to 20 per minute per peer address.

Both endpoints require `Authorization: Bearer <FMSTAR_CONTROL_TOKEN>`. CORS remains restricted to configured origins.

## AI and truthful status
The support endpoint uses the existing FMStar AI bridge and configured providers. If no live provider is available, the bridge may return its local degraded preview. The UI must label that response as degraded rather than claiming a live model answered.

The page also shows the current in-memory task count/status summary and non-sensitive MCP provider configuration. Task summaries disappear on backend restart and are not a persistent audit history. Generation performance telemetry (latency, success rate, output validation) is deliberately reported as unavailable until real event instrumentation and persistent metrics are implemented. Provider environment variables indicate configuration only; they do not prove that a provider is reachable or can generate media.

## Safety limits
- The support assistant can diagnose and suggest steps; it cannot edit repository files, change Render settings, or deploy code.
- Never paste API keys, passwords, payment details, or private user data into support chat.
- Token rotation is performed in Render. Revoke access by replacing the environment token.
- The current token is a shared control secret, not per-user identity or audit-grade account authorization. Use only for the owner's private control page.
- Rate limiting currently uses the existing in-process limiter. It is a basic abuse guard, not a distributed quota system.
- The static page is publicly downloadable; privacy is enforced by the backend API token, not by hiding the HTML file.

## Not included yet
Persistent metrics, generation-job timeline, automated remediation, per-user accounts, and one-click code repair are not implemented. They must not be displayed as operational capabilities until separately built and tested.
