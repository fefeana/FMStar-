# FMStar Security Review — 2026-12-14

Scope: source review of `server_3000.py`, `requirements.txt`, and branch metadata on `FMStar--v2`.
Base commit reviewed: `e9fe6c58472884f6c3cfcdc1f5e9a3d6cdd4004e`.

This is a source-level review, not a penetration test. Findings below are confirmed in the reviewed source unless marked as requiring runtime verification. No claim of zero vulnerabilities is made.

## Release-blocking findings

### Critical — task data was globally listable and used short identifiers (mitigated in this PR; account ownership remains unresolved)
- The reviewed base commit exposed recent tasks without an ID and used 8-character task IDs.
- This PR removes global task listing from both GET and POST task routes, requires a task ID, and changes task IDs to 32-byte cryptographically random URL-safe bearer capabilities.
- Possession of the task ID still grants read access. FMStar does not yet have a verified user-account/session identity and owner binding in this code path; therefore this is a significant mitigation, not full per-user authorization.

Remaining required remediation: introduce a real authenticated principal and bind each task to that principal before describing task privacy as account-isolated. Never put task IDs in public URLs, analytics, or logs.

### Critical — privileged API routes have no visible caller authentication
The reviewed dispatch accepts unauthenticated requests for:
- `POST /api/v1/mcp/call`
- `POST /api/v1/bridge/run`
- `POST /api/v1/studio/generate`
- `GET /api/v1/mcp/registry`
- `GET /api/v1/bridge/audit`

CORS is not authentication and does not stop direct HTTP clients. The MCP gateway token authenticates the backend to its gateway; it does not authenticate the public caller to FMStar.

Required remediation: define a real user/session identity and authorization policy. Keep public creative generation explicitly rate-limited if anonymous use is intended; protect administrative, bridge, task, and MCP operations. Never put a server secret in GitHub Pages or Android client code.

### High — client-controlled forwarding header defeated IP-based rate limits (partially mitigated in this PR)
- The old implementation trusted the first `X-Forwarded-For` value supplied by any caller.
- This PR ignores forwarded headers by default and uses the socket peer IP. Forwarded headers are considered only when `FMSTAR_TRUST_PROXY_HEADERS=true`, and then the rightmost value is parsed as an IP address.
- Do not enable this flag unless the hosting proxy is verified to append/overwrite the header in the expected way. The Render proxy behavior and trusted network boundary still require live verification.
- In-memory rate limits remain process-local and are not sufficient for multi-instance deployments.

Remaining remediation: verify Render's proxy behavior, configure trust only against verified proxy semantics, and move rate limits to a shared store if the service scales beyond one process/instance.

### High — internal exception details can be returned to callers
Several request handlers serialize `str(exc)` or exception details into HTTP responses, including general 500 handlers and MCP error detail. This can disclose implementation, upstream, or configuration information.

Required remediation: return stable generic error codes and correlation IDs to clients; log sanitized diagnostics server-side without secrets.

### High — security headers are inconsistent
The strict header helper is applied to selected legacy paths, but many API responses use `_send_json()` without strict headers. The reviewed helper also does not set a Content-Security-Policy or Referrer-Policy.

Required remediation: apply a consistent baseline to every response, with a CSP compatible with the existing UI, plus Referrer-Policy and Permissions-Policy. Validate before enforcing CSP to avoid breaking the studio.

### High — multiple legacy API routes are outside the common guard
Routes such as `/api/v1/audio/architect`, `/api/v1/ether/chat`, `/api/generate-ether`, `/api/v1/tracks`, `/api/agent/chat`, `/api/evaluate`, export/download, and share handlers have separate parsing/error paths and do not consistently share the v1 rate-limit/authentication checks.

Required remediation: inventory every route and apply one shared request-validation, size-limit, authentication/authorization, rate-limit, and safe-error middleware policy without removing supported UI features.

## Additional verified concerns

- `sanitize_text_input()` HTML-escapes input before it is passed to model prompts. This is not a substitute for context-aware output encoding or prompt-injection controls.
- `/api/v1/config/status` exposes configuration booleans and a configured bridge URL. Review whether this metadata should be public.
- `/api/v1/models` makes an authenticated upstream request; validate the configured upstream URL at startup and restrict it to HTTPS/approved hosts to reduce SSRF and misconfiguration risk.
- The branch API reports branch protection disabled for `FMStar--v2` at the reviewed commit. Enable protection/required CI checks before production releases.
- `pqc_crypto.py` explicitly labels SHA-256 preview fallbacks, but `build_signed_agent_bundle()` currently returns `"protected": True` even when `oqs_backed` is false. This must not be presented as real post-quantum encryption or a production signature. Rename the status to preview/unprotected or fail closed when real PQC is required.

## Safe remediation sequence

1. Preserve the existing UI and enumerate every API route and frontend caller.
2. Add tests for anonymous access, task IDOR/list disclosure, forged X-Forwarded-For, oversized/malformed payloads, CORS, and error redaction.
3. Establish identity/session ownership before implementing per-user task isolation. Do not invent a shared client-side API key.
4. Lock down MCP, bridge, audit, internal proxy, and administrative endpoints; allow only documented read-only public discovery where explicitly intended.
5. Centralize request parsing, size limits, rate limiting, security headers, and exception handling.
6. Add dependency/security scanning and secret scanning to CI; rotate any credential found in Git history or public artifacts.
7. Run CI, endpoint regression tests, and a live deployment smoke test before merging or enabling payments.

## Remediation status in this PR

- Task listing removed; all task creation paths use 256-bit random bearer capabilities; GET/POST task reads require a capability.
- Forwarded-IP spoofing is disabled by default; optional proxy trust is explicit and parses an IP address.
- JSON API responses receive the common security header baseline.
- Regression tests cover task capability length, rejection of global task listing, proxy-header handling, and security response headers.
- No UI files changed.
- Per-user account ownership is NOT implemented; a leaked capability still permits access to that task.
- Other release blockers in this report remain open.

## Release status

NOT READY for public production. This PR contains a partial task-disclosure mitigation only; it does not claim that all vulnerabilities have been remediated.
