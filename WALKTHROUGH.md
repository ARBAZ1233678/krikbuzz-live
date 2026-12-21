# Technical walkthrough preparation

The walkthrough is 50% of the evaluation. Do not memorize this file as a script. Run the system, read the implementation, use a debugger, and explain the decisions in your own words. The following answers are grounded in the initial code, not evidence of personal experience you have not yet acquired.

## Three explicitly advertised questions

**How does a reconnecting fan get every missed ball?** Browser stores last contiguous seq. Hub registers a queue first, takes DB high-water, reads persisted balls in order up to that high-water, sends `sync`, drains buffered live events, deduplicates by seq. An unexpected gap or overflow closes the connection; the client reconnects with its last contiguous seq. PostgreSQL is authoritative; Redis only signals a wakeup. Source: `app/main.py` WS handler, `app/realtime.py`, `static/app.js`.

**How do you stop AI from inventing stats?** Every output number comes from deterministic score state or the exact ball. Commentary model receives facts and controlled grammar; the exact rendered alternatives are independently checked before persistence. Ask model selects a known intent and its player/team scope is validated; deterministic renderer computes all numbers from snapshot. Unsupported questions refuse. Provider failure cannot interrupt delivery generation. Source: `app/ai.py`, `app/main.py` AI worker, `app/service.py`.

**What breaks first at 100,000 fans?** We have not load-tested 100k. Likely limits: socket descriptors/memory and network egress for fanout; one match row lock for heavy chat/prediction writes; aggregate leaderboard queries; database/outbox I/O and AI quotas. The current 120ms outbox poll is per replica, not per socket. Add more gateways/replicas, measure fanout, separate high-volume write paths and use an ordered durable event broker, cache/aggregate rankings, scale database readers and workers, shard match traffic, implement per-user quotas. Avoid claiming unlimited scaling.

## Code review exercises

| Question | What to inspect / explain |
|---|---|
| Why use persistent seq rather than a timestamp? | `Match.seq`, unique Ball key, ordered replay; timestamps collide and are not a reliable order. |
| What if both replicas generate a ball simultaneously? | Match row lock and persistent next_at, check within transaction. |
| What happens if DB commits but Redis fails? | Durable outbox reader polls; no missing event due to notification failure. |
| Why register a queue before reading high-water? | Avoid missing a delivery in replay/live race; explain duplicate suppression. |
| What if a slow client blocks? | Bounded per-connection queue, independent send task, send timeout, reconnect. |
| Why PostgreSQL and SQLite? | Production locking and multi-instance persistence; SQLite only local tests. |
| Why does a wide lock a prediction? | First actual delivery starts the over even if illegal. `over_started` tracks this. |
| How does prediction uniqueness survive concurrency? | Match lock + database unique constraint with cycle, innings and over. |
| How is a partial over scored? | Settled using actual runs at innings end; overs never reached are void. |
| Why doesn't over 16.5 mean 16.5 decimal overs? | 16 overs and 5 legal deliveries; rate = runs × 6 / legal balls. |
| How do wides and no-balls affect scoring? | Extra run added; legal ball count unchanged; free-hit flag persists; batter and bowler fields updated. |
| Why is an AI job persisted? | Recover after process death; lease prevents simultaneous normal work; retry invalid output. |
| Can the model execute SQL? | No. Fixed intent set and deterministic renderer, no arbitrary tools. |
| What if AI moderation is down? | Fail closed with 503, not approve abuse; direct abuse filter returns 422. |
| How are chat rate limits distributed? | Persist attempts, lock transaction, remove stale attempts, count last 10 seconds. |
| Can signup create an admin? | No; role assigned server side; authenticated role fetched from DB. |
| Why JWT and Argon2id? | Bearer contract; token expiry/audience; memory-hard hash. Explain localStorage trade-off and CSP. |
| How do offline users know scores aren't live? | Service worker cache + local last snapshot + offline banner and reconnect. |
| How are push duplicates handled? | Seq-tagged notifications; leased jobs, at-least-once retry, expired subscriptions cleanup. |
| Why no Next.js? | Same-origin static frontend keeps deployment simple, no extra Node build; task allows any stack. |
| What did AI generate? | Initial code/docs/tests from ChatGPT; describe your actual reviews, fixes, independent tests and learnings honestly. |
| What's the difference between a local and live load test? | Loopback avoids public network, TLS, hosting hardware, PostgreSQL/Redis and actual AI workload; retest production. |

## Practice actions before submitting

1. Explain the data model on paper without reading the code. Trace one legal ball, one wide, one wicket, then a reconnect.
2. Start local app; create two fans, predict, observe over settlement; disconnect one client; inspect its sequence before/after.
3. Change one scoring test and verify it fails, then fix it. Explain why the change matters.
4. Add a new grounded question phrasing or correct an actual bug. Write a regression test and commit real changes.
5. Deploy, perform live benchmark and inspect report. Explain the measured maximum and what it does **not** establish.
6. Test AI with a real provider; compare returned values with `/api/matches/demo`. Test outage and unsupported questions.
7. Practice a 20-minute technical interview with no notes. Be ready to open and explain any file and trade-off; don't claim untested infrastructure.
