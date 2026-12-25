# Final submission runbook

**Deadline from the provided portal:** 27 December 2026, 11:59 PM IST. You can submit early once the gates pass. Links lock on submission. Keep the live link working through 31 January 2027.

This is the final **source candidate**, not a claim that deployment or the actual AI/browser tests have already succeeded. Merge v1.1 and the Day 4 update plus final changes. If you made separate Day 3 work, compare overlapping files and preserve valid changes. No backdated or artificial commits; record actual AI assistance and independent verification.

## 1. Windows local run

Extract the ZIP, copy the source files into your existing Git working tree (keep `.git`, `.env`, `.venv`, and any database untouched). From PowerShell in the repository root:

```powershell
if (!(Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }; .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt; if ($LASTEXITCODE -eq 0) { if (!(Test-Path .env)) { Copy-Item .env.example .env; $secret= .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"; (Get-Content .env) -replace '^JWT_SECRET=.*', "JWT_SECRET=$secret" | Set-Content -Encoding utf8 .env }; .\.venv\Scripts\python.exe -m pytest -q; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 } }
```

Use `http://localhost:8000`. If SQLAlchemy's optional native extension is blocked by Windows Application Control, use the source installation workaround in README; do not change security policy. Expected baseline on the final package: 39 tests. Your machine may differ.

## 2. Real AI provider (mandatory)

Create a provider account with a working OpenAI-compatible Chat Completions API supporting JSON object output. Obtain the **actual model ID** and key in that provider's dashboard. Check quota/billing first: 34,560 balls/day at 2.5 seconds, about 10,000 requests/day if average batches have 3–4 balls, plus chat/Q&A and summaries. Increasing AI_BATCH_WAIT reduces request count but delays commentary; measure actual output and queue lag. Do not rely on a free quota without checking it. Do not publish credentials.

Set AI_BASE_URL, AI_MODEL, AI_API_KEY in the private local `.env`; from the project root run:

```powershell
.\.venv\Scripts\python.exe -m scripts.ai_smoke
```

Expect all six checks to pass; investigate any failed check, provider quota or unsupported structured-output setting before going live. The provider smoke calls consume quota. Local deterministic mode does not meet M6.

## 3. GitHub update

Check actual diffs first. Never include `.env`, `.env.production`, private keys, `.venv`, local database or ZIP. Do not replace Git history.

```powershell
git status; git diff --stat; git add .; git diff --cached --name-only
```

Review staged filenames and content. Then:

```powershell
git commit -m "feat: finalize match UI, offline support and production verification"; if ($LASTEXITCODE -eq 0) { git push origin main }; git status
```

Use your existing repository. Check GitHub incognito and update the README's actual deployment and test logins after verification. The original requirement says commits across the 5 days; if the existing history falls short, early submission does not guarantee this criterion. Do not manufacture history or claim work done on a different date.

## 4. Always-on production deployment (recommended: one Linux VM with Docker Compose)

One VM runs PostgreSQL, Redis, two FastAPI replicas, Nginx and Caddy HTTPS. This topology directly supports G1 without extra microservices. VM/domain/provider accounts, costs and credentials are not included. For VM/DNS setup, use an authorized hosting account; select sufficient RAM/storage and capacity for the long-running DB and AI jobs. The public site must stay online, not sleep.

Prerequisites: a Linux VM with Docker Engine and Compose plugin, a DNS hostname that resolves to its public IP, firewall inbound TCP 80/443 (and your restricted SSH access), and a real AI account. Do not expose DB, Redis, gateway or replica ports publicly. If using an existing TLS reverse proxy, use base Compose only and configure it to forward WebSockets to 127.0.0.1:8080.

On the VM:

```bash
git clone https://github.com/ARBAZ1233678/krikbuzz-live.git
cd krikbuzz-live
python3 -m venv .setup-venv
.setup-venv/bin/python -m pip install cryptography
.setup-venv/bin/python -m scripts.configure_production
```

The interactive generator creates `.env.production` (ignored by Git) with random JWT and DB secrets, VAPID keys, production flag, private admin login and your provider config. Back up the private env securely; don't regenerate VAPID or DB password on a live database. On Windows, use an appropriate Python executable if generating locally; securely transfer only the env file to the server. The generated file assumes a fresh production database; do not reuse an existing PostgreSQL data volume with different credentials.

```bash
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.https.yml config --quiet
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.https.yml up -d --build
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.https.yml ps
```

Open `https://YOUR_DNS_HOSTNAME/` and `/api/health`. If not healthy, inspect service logs (avoid exposing secrets). The HTTPS overlay is unexecuted here; verify certificates, firewall and proxy settings in your environment. Keep services up through judging. Back up PostgreSQL; never use `down -v` for a live site.

Run provider and queue checks on the actual VM:

```bash
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.https.yml exec -T api-a python -m scripts.ai_smoke
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.https.yml exec -T api-a python -m scripts.production_status
```

Repeat production_status after at least several minutes; `head_seq` must rise, recent AI commentary should complete and oldest pending age should stay bounded by normal batch/provider delays rather than grow indefinitely. Verify real three-highlight innings summaries after an innings ends.

## 5. Public API and load acceptance tests

On Windows (project folder), set your actual hostname, not a placeholder:

```powershell
$url = 'https://YOUR_DNS_HOSTNAME'; .\.venv\Scripts\python.exe -m scripts.live_acceptance $url; if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe scripts/load_test.py --url $url --clients 50 --balls 6 --reconnect 10 --output reports/public-50-client.json }
```

The test creates disposable users and makes real AI calls. Require all checks passing, zero missing/duplicate/out-of-order balls, every live latency under 1 second, reconnect replay correct. Synchronize server and test-client clocks (or report the limitation). A public test is separate from local evidence. On the VM, test both replicas directly (install requirements-dev in a test environment, not the app container):

```bash
python -m venv .test-venv
.test-venv/bin/python -m pip install -r requirements-dev.txt
.test-venv/bin/python scripts/load_test.py --url http://127.0.0.1:8001 --secondary-url http://127.0.0.1:8002 --clients 50 --balls 6 --reconnect 10 --output reports/production-replicas.json
```

Verify Redis actual pub/sub with `docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.https.yml exec -T redis redis-cli PUBSUB NUMSUB krikbuzz.events` (expect two subscriptions when both app instances are connected). Check both app logs and restart one replica during a separate manual reconnect test. If real Redis fails, periodic outbox polling should recover; do not claim G1 without observing both subscriptions and cross-replica delivery.

## 6. Browser / bonus gates

Open the public URL in a clean/incognito Chrome or Edge profile, then on a phone. Test first-time signup, login, scorecard, prediction accepted, lock/score/ranks, moderated chat, Ask top scorer, unsupported question, keyboard tab navigation, error/empty/loading states, and loss/recovery of network. Use browser devtools mobile width 390 and 320, check no horizontal page overflow. Optional Playwright test (run from an environment that permits browser navigation):

```powershell
.\.venv\Scripts\python.exe -m pip install playwright; .\.venv\Scripts\python.exe -m playwright install chromium; .\.venv\Scripts\python.exe scripts/browser_smoke.py $url
```

- **Offline scorecard:** Open while online, allow service worker to activate, visit Scorecard, turn off network, reload, confirm the saved scoreboard/scorecard and offline banner; restore network and confirm ordered recovery.
- **Voice Ask:** Use a supported browser with mic permission, speak “Who is the top scorer?”, compare the answer with the scorecard. Confirm read-aloud and denied-permission text fallback.
- **Wicket push:** Sign in, enable the bell, grant notifications, put the tab in background and wait for a simulated wicket. Confirm the OS notification and click-to-open. Verify unsubscribe. Never grant permissions in an untrusted browser profile; only your site.
- **AI innings summary:** Wait for innings end; confirm exactly three data-grounded highlights. Note the accelerated demo takes several minutes per innings.

Actual device testing is required. Save actual test evidence. No screenshots or performance claims have been fabricated.

## 7. Submit only after all checks

- Public GitHub repo with README.md, ARCHITECTURE.md, `.env.example`, AI usage log, test login instructions and actual test reports. Create a disposable fan using signup and record a **deliberately public fan-only** login if needed. Never publish admin credentials. Add your real HTTPS URL and verified feature status to README.
- Live link accessible without developer setup, incognito/mobile, real AI, always-on storage and simulator. Verify again before locking.
- Complete the code walkthrough practice in WALKTHROUGH.md. You must understand all code you ship and accurately describe ChatGPT-assisted implementation. No claim of guaranteed AIR 1.

Paste your repository URL, actual HTTPS URL and these three lines (only if verified):

> Krikbuzz Live is an always-running simulated T20 match centre with ordered live scores, reconnect replay, fan predictions, moderated chat and grounded AI answers.
> I built a mobile-first interface on FastAPI, PostgreSQL and Redis with asynchronous validated commentary, cached scorecards, voice and wicket notifications.
> Next I would scale fan-out and high-volume writes independently, measure larger workloads and optimize AI throughput and storage cost.

Remove any unverified feature claim. The portal asks for a 3-line description within 600 characters. Do not click Submit until the gates pass. Exact ranking, bonus weights and early-submission impact are not known.
