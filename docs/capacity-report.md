# Capacity report (PLT-09)

Scope (Annex B-1): PLT-09 "Up to 500 users, with 125 to 150 online at the same time".

## How it was tested

- Tool: Locust 2.48 (`loadtest/locustfile.py`, `loadtest/requirements.txt`; not a backend dependency).
- Load: 150 simulated staff users, spawned 15 per second, 5 minutes, headless. Each signs in once with demo sign-in,
  spread round-robin over the 14 seeded demo accounts (every role from CEO to service engineer), then runs only what
  its role can open, with 2 to 8 seconds between clicks.
- Mix per user (weights): unread-count poll 10, dashboard 4, customer search 5, inventory search 4, pipeline 3, inbox 3,
  my visits 3, service my jobs 3, approvals inbox 3, CEO view 2, quote draft create (then released) 1.
- Target: one API process, `uvicorn server:app` with no `--workers` (Emergent's standard supervisor runs a single
  uvicorn worker; confirm on the production plan), `JOBS_ENABLED=false`, against the dev database.
- Database: local MongoDB 8.3, dev DB with about 521,000 documents in 126 collections (233k audit rows, 64k
  notifications, 2.4k customers, 2.8k quotations, 2.2k tickets, 1,350 users). That is more data than JB Elite will
  have at go-live.
- Machine: Apple M2 MacBook Air, 8 cores, 8 GB RAM, macOS 15.6, with the API, MongoDB and the Locust client on the
  same laptop, **and other agents running Playwright suites on the same machine (load average 5 to 15)**. Numbers are
  pessimistic and noisy.

Re-run:

```
cd backend && .venv/bin/pip install -r ../loadtest/requirements.txt
DEMO_LOGIN=true JOBS_ENABLED=false .venv/bin/python -m uvicorn server:app --port 8021 &
.venv/bin/locust -f ../loadtest/locustfile.py --host http://localhost:8021 --headless -u 150 -r 15 -t 5m \
  --csv ../loadtest/results/run --only-summary
```

Needs `DEMO_LOGIN=true` on the target, so run it on a staging copy, never on production.

## Results (150 concurrent users, 5 minutes)

Response times in ms, before -> after the fixes below. Raw stats: `loadtest/results/before_stats.csv`,
`loadtest/results/after_stats.csv`.

| Endpoint | Requests | p50 | p95 | p99 |
|---|---|---|---|---|
| GET /notifications/unread-count | 2,159 | 19 -> 8 | 110 -> 90 | 2,100 -> 430 |
| GET /dashboard | 233 | 110 -> 75 | 360 -> 430 | 6,587 -> 910 |
| GET /dashboard/ceo | 134 | 530 -> 200 | 1,300 -> 1,200 | 3,200 -> 2,600 |
| GET /customers?q | 357 | 22 -> 22 | 130 -> 270 | 2,100 -> 1,500 |
| GET /inventory/items?q | 629 | 10 -> 10 | 91 -> 90 | 1,800 -> 360 |
| GET /opportunities | 206 | 33 -> 37 | 130 -> 220 | 2,200 -> 590 |
| GET /comms/messages | 555 | 19 -> 19 | 87 -> 160 | 2,200 -> 990 |
| GET /field/visits?mine | 170 | 8 -> 11 | 61 -> 130 | 2,200 -> 570 |
| GET /service/me/jobs | 176 | 11 -> 12 | 200 -> 250 | 2,200 -> 780 |
| GET /approvals/inbox | 450 | 25 -> 29 | 120 -> 180 | 1,900 -> 530 |
| POST /quotations | 50 | 14 -> 23 | 110 -> 860 | 7,696 -> 2,059 |
| POST /auth/demo-login | 150 | 31 -> 36 | 128 -> 120 | 128 -> 140 |
| **All requests** | 5,469 | **20 -> 15** | **280 -> 180** | **2,200 -> 630** |

- Throughput 17.8 -> 18.3 requests/s (the think time sets this, not the server). Failures: 1 of 5,347 before and 1 of
  5,469 after, both a single "connection reset" on the laptop's loopback, no HTTP errors.
- Only the CEO view had p95 above 1 s. Its p50 fell from 530 to 200 ms; in isolation it went from 0.89 s and 1,089
  MongoDB commands per call to 0.20 s and 106 commands. Its remaining p95 under load is mostly queueing on a laptop
  whose MongoDB was also serving other agents' test runs: in the after-run profile, single-document `_id` lookups
  took up to 650 ms, which is host contention, not query cost. p95 differences of around 100 ms between the two runs
  for light endpoints are within that noise.
- The p99 tail (one in a hundred requests at 0.4 to 2.6 s) comes from the single process: a heavy CEO view blocks
  others briefly. The p99 tail fell by two thirds after the fixes.

## Hot spots found and fixed

Found with the MongoDB profiler (`profile` level 1, `slowms` 50) during the baseline run, a per-call MongoDB command
counter, and cProfile of the CEO view.

| Hot spot | Cause | Fix | Commit |
|---|---|---|---|
| CEO view (and service metrics) | `repeat_failures` ran one ticket query per machine serial (hundreds per call) | One `$in` query for all serials, one equipment lookup for the repeats | `fix(service): load repeat-failure tickets in one query` |
| CEO view | The SLA rule was read from MongoDB once per ticket (about 1,000 reads per call) | `rules.get` caches each rule for 2 s per process, cleared on every edit, values deep-copied | `fix(rules): cache rule reads for 2 seconds per process` |
| Unread-count poll (most frequent call) | Three counts per poll, each scanning all of a user's unread notifications to filter by tier | One aggregate grouped by tier, covered by a new index `(user_id, read, tier)` | `fix(dashboard): project only shown fields, ...` |
| Dashboard | Loaded every open sales order and quotation with all fields to show 8 rows and counts | Projection to the fields shown; index `(status, committed_date)` for the sorted open-order scan | same |

Not changed (fine at JB Elite's volumes, candidates if data grows): the P&L aggregate over journal entries for the
CEO headline (`$unwind` over about 3,000 entries per company per call; precomputed monthly balances would remove it),
and unanchored regex customer search (a collection scan over 2,400 customers, 22 ms median under load).

All fixes kept the API suite green (497 passed against the test backend).

## 500 registered users

Registered users cost storage, not throughput: what matters is how many are online. The dev database already holds
1,350 user accounts (test runs create them) and every per-user query is indexed (`users.email`, `_id`; notifications
by `user_id`; tasks, visits, work orders and approvals by assignee). Sign-in, permissions and the unread poll do not
scan users. 500 registered users with 150 online is covered by this test; no separate scratch database was needed.

## Sizing for production (Emergent)

The test ran on a shared laptop, so production numbers will differ: Emergent's container CPU, its managed MongoDB
(network latency per query instead of loopback) and TLS all change the picture. Recommendations:

- One API process handled 150 concurrent users at p95 180 ms overall. Give the API at least 1 vCPU and 1 GB RAM.
  If Emergent allows it, `--workers 2` removes most of the p99 tail (jobs already use a Mongo leader lock, and the rule
  cache is per process with a 2 s window).
- MongoDB: managed instance close to the API (same region), with the indexes the app creates at startup.
- Re-run `loadtest/` against staging (with `DEMO_LOGIN=true` on staging only) before go-live and record the numbers
  here. Re-run when usage grows (runbook monthly checks).
