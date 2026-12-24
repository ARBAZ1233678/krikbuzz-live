# 24 December 2026 — AI reliability verification

Base: supplied Krikbuzz Live v1.1 archive (22 December). No separate 23 December source was available. No database schema or required endpoint changes.

## Measured local results

- Baseline regression: 17 passed.
- Updated suite: 34 passed, final run 6.63 seconds (see day4-tests.txt).
- Added 17 cases: HTTP request/response protocol and partial commentary validation, HTTP 429 Retry-After cooldown, transport timeout, malformed JSON, ten unsupported query cases, supported query and team consistency, live WebSocket balls while a mocked AI call is intentionally stalled, and chat fail-closed during simulated provider failure.
- Real-provider smoke command executed without credentials: NOT RUN (exit 2). The script's deterministic fixture was checked locally; actual provider responses are unverified.

Tests are local SQLite and mocked AI; no live provider, public network benchmark or PostgreSQL/Redis deployment was tested in this update. The two-instance deployment remains pending unless the participant independently verified it.

## Improvements and limitations

- HTTP 429 and selected transient upstream failures set a per-process cooldown. The worker reschedules pending jobs using the delay. No retry sleeps in the live scoring path. Multi-instance shared quotas are not coordinated by this mechanism.
- Additional conservative scope checks decline some unsupported or ambiguous match-statistic questions. This is not a proof of correct handling of all possible natural language questions. A narrow supported-statistics toolset is intentional.
- Real AI smoke command exercises the configured provider and refuses to count local fallback as successful AI usage. It does not test the entire deployment or guarantee sustainable throughput.

Next: configure provider privately, run `python -m scripts.ai_smoke`, validate commentary backlog and actual moderation on the deployed app, and verify continued match updates under real rate limits. Do not commit secrets or claim production performance based on these results.
