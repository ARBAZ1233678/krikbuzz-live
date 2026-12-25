# Krikbuzz Live

A mobile-first, always-running simulated T20 match centre for the India AI Open Full Stack Developer · Build challenge. **This is a simulated match, not a feed of real international cricket.**

## Quick start (local)

Python 3.11+ recommended. No Node build step is necessary. The original frontend is served by the same FastAPI application as REST and WebSockets, avoiding cross-origin configuration and unnecessary deployment components. The chosen design is CREX × Cricbuzz: teal on deep slate, Bricolage Grotesque score typography and Manrope body text (Google Fonts, with system-font fallback).

```bash
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env       # Windows: Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
# Put the generated value in JWT_SECRET in your private .env.
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000**. The simulator starts automatically and produces a delivery roughly every 2.5 seconds. The API documentation is at `/docs`. The default SQLite file persists across process restarts. The development server is not a production deployment.

### Windows one-command launcher

From the project root in PowerShell:

```powershell
.\scripts\start-windows.ps1
```

If Windows Application Control blocks SQLAlchemy's optional compiled extension, use:

```powershell
.\scripts\start-windows.ps1 -PureSqlAlchemy
```

The launcher creates a virtual environment if missing, installs dependencies, preserves an existing `.env`, generates a strong JWT secret for a new `.env`, checks imports and starts the local server. The optional mode installs the same SQLAlchemy release from source without its optional native extensions. It does not disable Windows security. If the managed computer disallows running PowerShell scripts, use the manual commands above or contact its administrator; do not change security policy. Other dependencies may still require allowed native binaries. Windows execution of this launcher has not been verified in the Linux build environment.

### Test logins

Fans can create an account directly on the site. For an administrator, set a dedicated `ADMIN_EMAIL` and strong `ADMIN_PASSWORD` (at least 12 characters) in `.env` before the first boot. The role is initialized on the server; signup always creates `fan`. Do not publish your actual admin password. For evaluator access, create a disposable **fan** account and record its credentials in the README only if you explicitly intend that account to be public. The test suite creates its own isolated accounts. No usable credentials or real API keys are included here.

### AI provider setup (required for full marks)

Set `AI_BASE_URL`, `AI_MODEL`, and `AI_API_KEY` for an OpenAI-compatible provider that supports structured JSON responses. The example URL targets Groq, but model availability, quotas, pricing and response schema must be confirmed on your actual account; no provider is preselected or claimed to work without credentials. Configure `AI_BATCH_SIZE` and `AI_BATCH_WAIT` according to measured throughput. The default 2.5-second interval produces about 34,560 deliveries/day, roughly 1.42 million over 41 days. Confirm sustained request and token quotas, and a budget cap/monitoring, before deploying. A free tier is not guaranteed to handle this.

Without a key, the local development mode labels commentary as **local**, uses a limited deterministic abuse filter, and answers known match-statistics questions without an LLM. This mode is useful for testing but **does not meet the full AI requirement**. `PRODUCTION=true` refuses to start without a real AI configuration, PostgreSQL and a strong JWT secret. Deploy against a new production database so previous local-mode commentary is not confused with AI output.

Real AI processing uses a constrained language grammar for every delivery, validated against its exact facts; rejected lines stay pending and retry. Ask uses an LLM-selected, independently checked statistics intent and a deterministic renderer. No arbitrary SQL, unverified number generation or user-supplied instructions are executed. Provider outages cannot stop scoring, and chat fails closed (503) if moderation cannot be completed. Direct profanity/threat filters return 422 before the model call. A provider outage can leave commentary pending; it is **not** falsely labeled AI generated.

### Wicket notifications

```bash
python scripts/generate_vapid.py
```

Copy the two output values into your **private** `.env`, set `VAPID_SUBJECT` to a real contact mailto address, and restart. Sign in as a fan and click the notification bell in a browser supporting Web Push. HTTPS is required in production (localhost is normally a secure context). A second click unsubscribes the browser. The service worker shows wicket notifications. Some browsers/platforms require an installed PWA or do not support Web Push. Test on a real supported browser, including voice input/output permissions. Neither real push nor real speech has been verified in the build environment.

## Two-instance production deployment

The repository includes a Dockerfile, PostgreSQL, Redis, two identical app replicas and a WebSocket-aware Nginx gateway in Docker Compose. Use an **always-on** VM or suitable hosting service until 31 January 2027. Choose a hosting/AI budget first. Free sleeping services are not suitable. A single replica is sufficient for M1–M7 but cannot demonstrate G1.

1. Install Docker Engine and Compose on your own server. Copy `.env.example` to `.env` (never commit it).
2. Set `PRODUCTION=true`, strong `JWT_SECRET`, `POSTGRES_PASSWORD`, dedicated admin configuration, working AI credentials and VAPID pair. Set `BALL_INTERVAL=2.5`. Compose injects the internal PostgreSQL and Redis URLs. If using a managed database, edit the Compose environment values to use its connection string, not the bundled database.
3. Run `docker compose up -d --build`. Inspect `docker compose ps` and `docker compose logs -f api-a api-b`. The gateway is `http://localhost:8080`, with each replica accessible locally on ports 8001 and 8002. Both replicas share the database and Redis. Back up PostgreSQL; `docker compose down -v` **deletes the database**.
4. Put an HTTPS reverse proxy in front of `127.0.0.1:8080`, configure your domain/DNS and TLS certificate, forward WebSocket Upgrade and Connection headers, and keep read timeout above 60 seconds. Bind internal service ports to loopback, restrict firewall access and enable restarts. Do not expose Redis or PostgreSQL to the internet. Configure host/VM backups and alerts for service failures, database growth, AI job backlog and API quota.
5. Verify from incognito, with both replicas active, then run the live tests below. Kill one replica and check automatic reconnect. Test each replica directly from the host and compare ball sequences. **Do not claim G1 until the actual two-instance test passes.**

The application container has a health probe against `/api/health`; the gateway waits for both replicas to be healthy at startup. A 503 signals a database failure or a simulator stalled for over 15 seconds beyond its next scheduled delivery. Docker health status alone does not restart an unhealthy process; investigate logs or configure host monitoring. The Compose setup is provided but was not executed in the build environment (Docker/PostgreSQL/Redis client libraries unavailable there). There is no live URL yet. `create_all` initializes a fresh database; subsequent schema changes require an explicit migration. Keep production data when deploying updates.

## Contract

All endpoints are relative to the same origin as the web app. `Authorization: Bearer <token>` is required for predictions, chat writes, administration and push subscriptions. Public scoreboard, ball history, leaderboard and Ask work without login. `/api/auth/signup` returns role `fan` regardless of extra fields in the request.

| Method | Endpoint | Request / response |
|---|---|---|
| GET | `/api/health` | `{"status":"ok"}` |
| POST | `/api/auth/signup` | `{email,password,name}` → `{token,user}` |
| POST | `/api/auth/login` | `{email,password}` → `{token,user}` |
| GET | `/api/matches` | `{matches:[...]}` including `demo` |
| GET | `/api/matches/demo/balls?since=0` | `{balls:[...]}` strictly after `since` in ascending order |
| WS | `/ws?matchId=demo&since=0` | `type:ball`, integer `seq`; ordered replay then live. `sync` marks end of replay. Other event types: `commentary`, `chat`, `leaderboard`, `prediction_result`, `innings_summary`, `ping`. |
| POST | `/api/matches/demo/predictions` | `{innings,over,bucket}`; optional `cycle` for stale-client protection. 1-based innings and over. |
| GET | `/api/matches/demo/leaderboard` | `{leaderboard:[...]}` |
| POST | `/api/matches/demo/chat` | `{text}` → `{message}`; 422 abuse, 429 rate limit |
| POST | `/api/matches/demo/ask` | `{question}` → `{answer,source_seq,grounded}` |
| POST | `/api/matches/demo/simulate` | Admin only → `{ball}`. No body required. |

Additional routes are used only for required functionality: match snapshot, chat history, your predictions, account verification, push configuration/subscription. WebSocket connects anonymously for public match data. The JSON ball record includes `runs` (total added), `bat_runs`, `extras`, `extra_type`, `wicket`, `legal`, `over`, `ball`, `overs`, `score`, `wickets`, `seq`, `created_at`, `cycle`, and commentary status. An illegal delivery repeats the legal-ball position but never repeats the sequence. `GET /balls` streams a fixed high-water snapshot in chunks (same JSON contract). Initial UI uses `/api/matches/demo` then resumes from its exact sequence, avoiding replaying all historical deliveries unnecessarily.

### Predictions

One-based `innings` and `over` are assumed because the brief does not specify indexing. During an active over, predict the following over. At the boundary, the upcoming over is available until its first delivery, including a wide or no-ball. The match row lock protects this decision and a unique database constraint prevents duplicates. Correct bucket +10, adjacent +3, otherwise 0. A final partial over is settled on innings completion with its actual total; predictions for future overs that never occur are void. Leaderboard totals accumulate across cycles; each cycle allows fresh predictions. This is a no-money points game. Chat limits all submission attempts (including rejected abuse) to five in any rolling ten seconds, guarding moderation cost and spam.

## Run tests

```bash
pytest -q
node --check static/app.js  # optional JS syntax check
node --check static/sw.js
python scripts/smoke.py http://localhost:8000
python scripts/load_test.py --url http://localhost:8000 --clients 50 --balls 6 --reconnect 10 --output reports/my-live-50.json
```

For a remote load test, synchronize client/server clocks (the reported delay uses server delivery timestamps), run only against infrastructure you own, and record region, instance specs, AI configuration and actual commit SHA. The bundled report is **local single-instance SQLite / loopback**, not Internet or two-instance performance. It does not establish support for 100,000 fans. `scripts/browser_smoke.py` is an optional Playwright test (`pip install playwright` and `playwright install chromium`); it was written but browser access to the local server was blocked by environment policy, so it has not completed. Test keyboard navigation, mobile viewport, offline cache, chat moderation, voice and actual wicket push after deployment. See `EVALUATION.md`.

## Feature status

| Requirement | Initial implementation status |
|---|---|
| M1 Auth / roles | Implemented, local contract tests passed |
| M2 Simulator / storage / legal-ball scoring | Implemented, local 10,000-delivery invariants and persistence tests passed |
| M3 Realtime / replay | Implemented, local 50-client transport report included; retest public link |
| M4 Predictions / live leaderboard | Implemented, local scoring and concurrency tests passed |
| M5 Chat / rate limit / AI moderation | Implemented, local filter/rate tests and mocked AI contract; actual provider moderation pending |
| M6 Commentary / grounded Ask | Implemented, local facts and mocked model guard tests; real API pending |
| M7 Responsive UI / states / tests / docs | Implemented, JS syntax checked; browser acceptance pending |
| G1 Two replicas / Redis | Config and code included; real deployment and failure test pending |
| G2 Innings summary | Implemented, local summary and mocked AI checks; real provider pending |
| B1 Push / B2 PWA / B3 Voice | Implemented; real browser/HTTPS permission tests pending |

**No claim of full points, final ranking or live completion is made.** Use the remaining competition days for genuine implementation review, deployment, testing, documented fixes, and walkthrough practice. Keep the live link working through 31 January. The submission deadline on the provided portal is 27 December 2026, 11:59 PM IST. Links lock on submission.

See [ARCHITECTURE.md](ARCHITECTURE.md), [EVALUATION.md](EVALUATION.md), [AI_USAGE.md](AI_USAGE.md), [WALKTHROUGH.md](WALKTHROUGH.md) and `reports/`.

## Day 2 maintenance update

See [reports/day2-validation.md](reports/day2-validation.md) for the actual regression and localhost load test results and verification limitations.

## 24 December — AI reliability update

Run the opt-in real provider smoke test from the project root after setting `AI_BASE_URL`, `AI_MODEL` and `AI_API_KEY` in your private `.env`:

```powershell
.\.venv\Scripts\python.exe -m scripts.ai_smoke
```

The test consumes a small amount of provider quota. It sends synthetic match facts, checks eight commentary lines, grounded top scorer output, out-of-scope refusal, contextual moderation and three innings highlights. It checks that AI-dependent cases really received a successful provider response, rather than counting a deterministic fallback as a pass. Exit code 2 means credentials are missing; 1 means a check failed; 0 means all checks passed. A smoke pass does not establish continuous production throughput. Do not print or commit the API key.

Transient provider errors (including HTTP 429) now trigger a bounded, per-process cooldown using `Retry-After` where provided. Pending commentary/summary jobs are released for retry; balls still publish without waiting for AI. The cooldown is not a cluster-wide quota limiter. The Ask guard now refuses unsupported historical/competition scopes, ambiguous multi-player/team questions and certain unsupported statistics instead of silently answering a different question. Supported statistics remain deterministically rendered from the match snapshot. See `reports/day4-ai-validation.md` for measured local results and remaining checks.

## Final release candidate (24 December)

See [SUBMISSION.md](SUBMISSION.md) for exact local setup, HTTPS production Compose overlay, environment generator, real AI smoke, public/replica benchmark, and manual browser gates. [Final validation](reports/final-validation.md) reports 39 local automated tests and a real two-process shared-SQLite loopback benchmark. The live deployment, PostgreSQL/Redis, actual provider and device bonus tests remain **unverified** until you perform them. Test login instructions above are intentional; do not publish a real admin login. The final UI includes versioned PWA assets, compact broadcast styling, wicket/boundary status, improved reconnect and responsive touch targets. No additional feature scope was introduced.
