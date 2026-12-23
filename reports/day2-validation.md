# Day 2 validation — 22 December 2026

Changes: Windows PowerShell launcher with optional pure-Python SQLAlchemy installation; database/simulator readiness checks; container health probe; move Argon2 signup hashing outside the write transaction; WebSocket cancellation and queue-task cleanup.

Initial regression run: 16 passed, 1 failed (`test_replay_and_fanout`, cancellation during WebSocket context teardown). After cleanup fix: 17 passed twice (5.11s, 4.86s). The failure output is not published because the test fixture included a temporary authentication token. The final passing output is in `day2-tests.txt`.

Basic HTTP smoke contract passed. The 50-client local load test received 300/300 deliveries, maximum 20.66ms, zero missing/duplicate/out-of-order deliveries and recovered 30 missed deliveries across 10 reconnecting clients. See `day2-50-client.json` for actual report.

Environment: Linux, SQLite, single local Uvicorn process, loopback, AI local mode, 1-second simulator interval (accelerated test); default deployment interval remains 2.5 seconds. No comparison with previous timings is claimed because test settings differ. Windows launcher syntax/execution, Docker healthcheck, actual PostgreSQL/Redis, real AI, public deployment, PWA, notifications and voice remain unverified here.
