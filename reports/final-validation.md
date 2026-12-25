# Final candidate validation — 24 December 2026

Merged v1.1 and the Day 4 AI update. No separate Day 3 patch was available in the build environment. Final source includes all prior changes plus the release changes documented in AI_USAGE.md. Any separately made changes must be reconciled before copying files.

## Verified here
- 39 automated tests passed (SQLite; mocked model responses where AI is exercised). See `final-tests.txt`.
- Basic HTTP API smoke passed against a running Uvicorn process; see `final-smoke.txt`.
- Two Uvicorn processes using the same fresh SQLite file, simulator interval 2.5 seconds, local deterministic commentary. 25 independent WebSocket fans per process, six live deliveries each (300 total), zero missing, out-of-order or duplicate deliveries. 10 fans disconnected and reconnected to the other process; 20 missed deliveries recovered. Maximum latency 55.13 ms, P99 54.99 ms. See `final-two-process-local.json`. The server and benchmark shared the same clock. No PostgreSQL or Redis in this test.
- JavaScript syntax checks passed (`node --check static/app.js`, `node --check static/sw.js`). Python modules compile. Static asset/manifest and CSP route tests passed. These are not visual or browser runtime tests.

## Not verified here / required before submitting
- Chromium navigation to the local app was blocked (`net::ERR_BLOCKED_BY_ADMINISTRATOR`). UI rendering, mobile/desktop interactions, PWA offline reload and actual accessibility remain manual/browser checks.
- Docker, PostgreSQL, Redis, and actual Web Push libraries/services were unavailable in this environment. Compose, Caddy and real two-replica PostgreSQL/Redis operation are not verified.
- Real AI credentials were not supplied. Real model commentary, moderation, grounded question handling, innings summaries and sustained quota remain unverified. The live acceptance script is provided, not a passed report.
- Voice recognition, microphone access, speech playback and actual wicket push notifications require a supported HTTPS browser and real service configuration.
- Public hosting, repo push and submission were not performed. Do not describe this as a verified production release until the checks in SUBMISSION.md pass.
