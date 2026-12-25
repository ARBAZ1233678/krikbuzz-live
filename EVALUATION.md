# Submission and evaluation checklist

Target: 100 core + up to 30 bonus raw points, and a strong independent technical walkthrough. The bonus normalization and exact ranking are not specified; do not claim a guaranteed score.

| Area | Official points | Initial evidence | Live acceptance gate |
|---|---:|---|---|
| Auth / roles | 10 | Local API tests | Signup/login, fan 403, admin simulate, expired/invalid tokens, secure config |
| Live feed / model | 12 | 10,000-ball invariant test, persistence tests | Legal overs incl wides/no-balls, scoreboard exact, 2.5s loop, seq continues after restart |
| Realtime | 20 | 50-client local report, replay unit test | 50 independent connections to public link; every ball under 1s; disconnect and replay; 2 replicas if G1 |
| Predictions | 15 | Concurrent uniqueness + scoring tests | Use two real fans; lock after first delivery, adjacent +3, exact +10, realtime leaderboard |
| Fan chat | 10 | Local chat/rate tests; mocked AI | Two clients realtime, abuse 422 with actual provider, 6th attempt 429, provider fail-closed |
| AI | 18 | Fact-only local mode and mocked validation | Real provider commentary for every delivery, top scorer / refusal tests, outage doesn't block score |
| Engineering | 15 | Source, test suite, docs, JS syntax | Mobile/desktop, keyboard, errors/empty/loading, README/test logins, architecture, genuine commits |
| G1 | Good to have | Compose / shared DB / Redis wakeup code | Two real replicas; Redis cross-instance events, disconnect Redis, restart one replica |
| G2 | Good to have | 3-highlight tests | Actual AI highlights after innings ends |
| B1 | Bonus | Push code + VAPID generator | HTTPS, permission granted, real wicket push while browser in background |
| B2 | Bonus | Service worker + local snapshot | Visit online, offline, reload, show last exact scorecard; reconnect and recover |
| B3 | Bonus | Browser Web Speech code | Real supported browser, voice question + read answer, permission denial fallback |

## Required production checks before submission

- [ ] Configure real AI provider and verify a sustained commentary run without accumulating pending jobs. Record costs and errors, do not assume free tier suffices.
- [ ] Deploy on always-on HTTPS hosting. Configure VAPID; verify production PostgreSQL, Redis, TLS and DB backups. Keep service alive until 31 January 2027.
- [ ] Run `scripts/smoke.py` and all official contract endpoints on public link; record actual test output and commit SHA.
- [ ] Run `scripts/load_test.py --clients 50 --balls 6 --reconnect 10 --url <your-own-live-url>`. If clocks differ, document latency uncertainty. Test both instances separately through a controlled route. Run a sustained test and restart one instance during a longer test.
- [ ] Review `reports/local-50-client.json`: local loopback only; not deployed or distributed. Do not publish misleading metrics.
- [ ] Use a clean browser at desktop and 390px mobile. Run `scripts/browser_smoke.py`; check tab keyboard navigation and screen-reader labels, verify local PWA cache, denial of notification/voice permissions, empty/error/loading and reconnect states.
- [ ] Confirm AI returns supported statistics, refuses historical/unavailable data, rejects prompt injection, and does not invent a player or number. Build a larger real-provider question test set; mock tests are not enough.
- [ ] Scan code and Git history for secrets. Confirm API keys and real admin password are absent. Create disposable test fan login if needed.
- [ ] Explain every important module and independently make a small change. Update AI usage log, README and architecture with actual deployed services, limits and tests.
- [ ] Keep a genuine commit history across the competition period; review and improve code rather than manufacturing commits.
- [ ] Final incognito test immediately before locking submission links, and keep monitoring during judging.

## Three-line description draft (update after actual deployment)

Krikbuzz Live is a mobile-first simulated cricket match centre with persistent ball-by-ball scores, ordered reconnect replay, fan predictions, moderated chat and data-grounded match intelligence.
FastAPI, PostgreSQL, Redis and asynchronous validated AI jobs power the live feed; the browser supports a cached scorecard, voice questions and wicket push notifications where supported.
Next I would measure production load, separate high-volume write paths, and extend durable event streaming for much larger concurrent audiences.

This is a draft only; remove any claimed functionality that has not been verified before submission. The portal requires a public repo with README.md and ARCHITECTURE.md, accurate AI usage, and a working live link. Do not submit until verified.

### 24 December AI reliability verification

See `reports/day4-ai-validation.md` and `reports/day4-tests.txt`. The provider protocol, rate-limit cooldown, unsupported questions, asynchronous commentary and fail-closed moderation were exercised with mocks. M5, M6 and G2 still require actual provider verification using `python -m scripts.ai_smoke`, followed by deployed end-to-end tests. These results do not establish production AI availability, cost or marks.

## Final candidate

See `SUBMISSION.md` for the actionable release gates. `reports/final-validation.md` separates the 39 passing local tests, two-process SQLite benchmark and static checks from unresolved production and browser checks. Both real model and actual two-instance PostgreSQL/Redis validation are outstanding. Do not treat the source candidate as a passed production evaluation.
