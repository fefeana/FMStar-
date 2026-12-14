# FMStar Creative Brain — Architecture Foundation

## Status
This is a foundation specification and provider-neutral skill loader. It does not claim that an LLM has been trained, OmniRoute is live, or media providers are configured. The runtime skill registry is planning-only until integrated with an authenticated API route and verified model adapter.

## Components
- Creative Brain: understands the brief, selects approved skills, creates alternatives, plans work and coordinates review.
- OmniRoute adapter: routes reasoning requests to configured, experienced models using server-side credentials. Verify each model's real catalogue and modality support.
- Media adapters: image, video, music/audio, speech-to-text and text-to-speech are separate capabilities. A chat endpoint is not a media generator.
- Quality reviewer: validates plans and returned assets, identifies failures and requests bounded retries.
- Project memory: retains user-approved style guides and continuity sheets with explicit access, retention and deletion rules.

## Lifecycle
1. Validate task type and bounded user input.
2. Select skills from a fixed server-side allowlist; never load arbitrary paths or execute skill text as code.
3. Keep system instructions, skill references and user content separate.
4. Request a structured plan from a configured model and validate its schema.
5. Present alternatives and estimated cost; require approval before paid execution or publishing.
6. Execute through explicit provider adapters and job records; verify returned asset metadata.
7. Run quality checks and bounded retries; preserve the original result and audit revisions.

## Security and reliability
Server-side keys only; strict allowlists and schemas; input/output limits; timeouts; quotas; idempotency; per-account ownership; server-side tool registry; no model-directed shell execution or arbitrary URLs; bounded retries and circuit breakers; provenance for model/provider/version and skill versions.

## Current implementation
The module ai-brain/creative_brain/skill_registry.py provides a fixed catalogue and builds planning context. It does not call a model, invoke tools, create media, persist personal memory or deploy itself. Existing ai-brain service entrypoints are left untouched pending a separate migration review because their current demo behavior must not be mistaken for real generation.
