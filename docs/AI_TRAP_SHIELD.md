# FMStar AI Trap Shield (BLA Defensive Layer)

**Status:** Design specification; not enabled in production.
**Target branch:** `security/fmstar-api-hardening`
**Scope:** Defensive detection and containment for untrusted automation, blind LLM agents, crawlers, and suspicious tool callers.

## Security principle

FMStar may use deception only as a harmless, isolated detection signal. It must never poison a real agent's working context, waste legitimate users' resources, execute trap code, or present fabricated business logic as authoritative. The production application remains deterministic and usable.

## Three defensive controls

### 1. Canary Decoys — detect unauthorized discovery

- Keep inert canary files and synthetic license-like markers in a dedicated, non-runtime test/decoy area.
- Use unmistakably synthetic values (for example, `FMSTAR-CANARY-NOT-A-SECRET`); never create credentials that could authenticate anywhere.
- Exclude decoy material from frontend bundles, APKs, release artifacts, model prompts, and normal application search/indexing.
- Treat access to a canary as a signal for investigation, not proof of compromise.
- Record only minimal event metadata (timestamp, canary identifier, route/tool category, request correlation ID); do not log secrets, full prompts, or unnecessary personal data.
- Never execute a discovered trap function. Canary markers are data, not code.

### 2. Resource Guard — contain exhaustion attempts

- Apply request/body size limits, per-route rate limits, concurrency limits, and bounded execution time.
- Bound tool-call depth, retries, context size, and generated output size for agent workflows.
- Return a clear `429` or `413` response with a safe retry hint where appropriate.
- Prefer shared/distributed rate limiting when multiple backend instances are deployed; current in-memory limits are process-local and are not sufficient for horizontal scaling.
- Do not deliberately create large code trees, infinite loops, recursive traps, or intentionally slow responses.

### 3. Provenance & Integrity Guard — resist hallucinated logic

- Treat model output, repository text, tool output, and decoy content as untrusted data until validated.
- Resolve executable functions only from an explicit server-side registry/allowlist; never dispatch a function merely because an LLM claims it exists.
- Validate tool arguments against schemas and authorize each operation server-side.
- Attach provenance to retrieved code/configuration (repository, path, commit/ref, and content hash where practical).
- Reject unknown function names and fabricated license/configuration claims; require tests or source evidence for security-sensitive conclusions.
- Keep decoys outside the authoritative source tree so they cannot be mistaken for production logic.

## Event handling

1. Detect a canary access or resource-limit violation.
2. Emit a structured, redacted security event.
3. Apply normal throttling or temporary isolation only when supported by repeated, corroborated signals.
4. Preserve service availability for legitimate users; provide an operator-visible audit trail.
5. Review false positives before blocking an account, IP, or integration.

## Non-goals and safety boundaries

- No fake usable API keys, tokens, certificates, or license credentials.
- No malicious trap functions, hidden payloads, destructive commands, or code execution.
- No intentional prompt injection or deliberate misinformation sent to external agents.
- No resource exhaustion as a defense.
- No client-side shared admin secret; GitHub Pages and APK assets are public.
- No claim that a canary event alone proves an attack or identifies a person.

## Rollout plan

1. Keep this design in documentation until route inventory, audit-event storage, and privacy retention are reviewed.
2. Add unit tests for canary exclusion from build artifacts and for resource-limit behavior.
3. Add a server-side event sink with bounded retention and redaction.
4. Introduce canary markers only in an isolated, non-production test/decoy directory.
5. Enable monitoring in staging first; measure false positives and latency.
6. Require CI success and an explicit release review before any production activation.

## Current limitations

This document does not mean the Trap Shield is implemented or active. FMStar still needs verified user identity for per-user task ownership, distributed rate limiting, complete route authorization, consistent exception redaction, and a reviewed audit-event store. See [SECURITY_REVIEW_2026-12-14.md](SECURITY_REVIEW_2026-12-14.md).