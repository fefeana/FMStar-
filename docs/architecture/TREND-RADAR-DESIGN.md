# FMStar Trend Radar — Data and Product Design

## Status
Approved design foundation. No live platform feeds, daily scheduler, analytics dashboard or regional statistics are claimed as implemented.

## User experience
Users select a coarse country/region/city and preferred languages; precise GPS is unnecessary. A daily digest shows leading and fastest-growing topics, platform coverage, observation window, source freshness and confidence. Compare the selected region with global signals. A selected topic can become an original Creative Brain brief; user approval is required before generation or publishing.

## Source adapters
Build separate adapters for YouTube Data API, Meta/Instagram Graph API, Threads API and TikTok approved APIs where access, app review and regional availability permit. Use licensed trend providers or public datasets only when APIs do not expose a metric. Each adapter documents supported regions/languages, metric definitions, quota, rate limits, retention, terms and last successful sync. Missing access is shown as unavailable, never replaced with fabricated estimates.

## Metric integrity
Search volume, views, likes, comments, shares and engagement rate are different measures. Normalize only comparable metrics. Store source, metric, query, geography, sample size, observation window, collected_at and coverage notes. Display confidence and missing-source coverage. Label forecasts as estimates and back-test them.

## Privacy and operations
Use coarse user-selected geography and aggregated trends. Do not infer sensitive traits or collect private messages. Keep OAuth tokens encrypted server-side with minimum scopes and revocation. Use retention limits, access controls and audit logs. Run scheduled incremental sync with quotas, caching, jittered backoff, circuit breakers and stale-data labels. Do not block studio generation on analytics. Disclose paid API costs before activation.

## Rollout
1. Source inventory and access/terms matrix.
2. Read-only prototype for one approved source.
3. Normalized storage and aggregation tests.
4. Daily job and failure monitoring.
5. Dashboard integration without replacing the current studio UI.
6. Creative Brain handoff and feedback loop.
