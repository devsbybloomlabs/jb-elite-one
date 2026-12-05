# Deploy and ops

How JB Elite One ships (Emergent, Vercel, EAS), the staging security settings, backups and restore, rollback, and the capacity test.

Source of truth: `docs/runbook.md` (go-live steps), `docs/security.md`, `docs/capacity-report.md`. The runbook states that nothing in it has been run against a live host yet.

## What ships where

| Part | Folder | Host | How |
|---|---|---|---|
| API | `backend/` | Emergent (staging, then production) | `emergent-update` skill; `uvicorn server:app` on :8001 |
| Staff app and portal | `frontend/` | Emergent | same deploy as the API |
| Website | `website/` | Vercel preview, then JB Elite's domain (WEB-04) | static export, root dir `website` |
| Mobile | `mobile/` | EAS, TestFlight and Play internal, then stores | `eas build`, `eas submit` |
| Database | MongoDB | Emergent-managed MongoDB or Atlas | backups below |

- Keep `backend/` and `frontend/` Emergent-compatible: uvicorn `server:app` on :8001 under `/api`, CRA with yarn on :3000, MongoDB. Staff guides live inside `backend/` for this reason.
- There are no separate workers on Emergent; jobs run in-process ([jobs-and-rules.md](jobs-and-rules.md)).
- The repo has no git remote configured yet. Create the GitHub repo under Bloom DevLabs first; Emergent and Vercel both pull from GitHub.
- Run the `deploy-check` skill before any deploy and ship with the `emergent-update` skill. A per-project `.emergent-update.json` is not present in the repo (unconfirmed whether it is needed).
- `GET /api/health` returns `{"status":"ok","release":...}` and the release must match `backend/version.py`. Bump `RELEASE` for each deploy so rollbacks are identifiable.

## Settings per environment

Names only; values live in the host's secret settings, never in git. Full table in [env-vars.md](env-vars.md).

| Setting | Local | Staging | Production |
|---|---|---|---|
| `DEMO_LOGIN` | true | true only for demos or E2E runs | false |
| `MFA_ENFORCE` | false | true | true |
| `CORS_ORIGINS` | `*` | app and website origins | app and website origins |
| `JWT_SECRET` | dev default | random, 32+ chars | random, different from staging |
| `FIELD_ENCRYPTION_KEY` | dev | own key | own key, kept in Bloom's password vault |
| `TEAMS_CLIENT_STATE`, `BLOOM_WEBHOOK_SECRET` | dev defaults (warned) | random, 16+ chars (runbook says 32+) | random |
| `AI_PROVIDER` | mock | claude with a Bloom key | claude with JB Elite's key (AI-10) |
| `M365_MODE`, `BLOOM_MODE`, `PUSH_MODE` | mock | graph, live, expo as inputs arrive | same |
| `PORTAL_BASE_URL` | unset | staging app origin | production app origin |

## Startup guard (PLT-08)

`core/startup_checks.enforce()` runs in the app lifespan. When `DEMO_LOGIN` is not `true`, the API refuses to start if `JWT_SECRET` is empty, a known dev value or shorter than 32 characters, or if `TEAMS_CLIENT_STATE` or `BLOOM_WEBHOOK_SECRET` is unset, shorter than 16 characters or the public dev default, in every mode (mock included, because the webhooks are public). With demo login on it starts and logs a warning per dev webhook secret. The webhooks also reject the dev secrets themselves unless `DEMO_LOGIN=true`.

> **Warning** Never rotate `JWT_SECRET` while `FIELD_ENCRYPTION_KEY` is unset: the encryption key is derived from it and encrypted fields (MFA secrets, government ids, bank details) would become unreadable.

## Staging checklist

1. Push `main`, add the Emergent deploy key, set the staging settings.
2. Deploy; check `/api/health` and the release label.
3. First start seeds synthetic data into an empty database. For a clean go-live database import client exports instead (PLT-10, templates in `templates/import/`).
4. Website: Vercel project with root dir `website`, set the `NEXT_PUBLIC_*` values, add the preview origin to `CORS_ORIGINS`.
5. Smoke test: sign in with MFA, CEO dashboard, RFQ to quotation, portal sign-in, a website inquiry in Marketing > Leads, `/help`.
6. Run the E2E suite against staging (`E2E_API_URL`, `E2E_WEB_URL`, `E2E_SITE_URL`) with `DEMO_LOGIN=true` for the run only.

## Backups and restore (PLT-08)

| Script | Use |
|---|---|
| `backend/scripts/backup.sh [dir] [retention_days]` | `mongodump --gzip` archive named by UTC timestamp, written to `.partial` first, fails non-zero on error or empty archive, prunes old archives (default 14 days) |
| `backend/scripts/restore.sh <archive> <target_db> [--force]` | Restore into any database name; refuses the live `DB_NAME` without `--force` (exit 4) |
| `backend/scripts/verify_restore.py <source_db> <target_db> [--drop-target]` | Compare document counts per collection; non-zero on any difference |

- Env: `MONGO_URL`, `DB_NAME`, optional `BACKUP_DIR` and `BACKUP_RETENTION_DAYS`. Needs `mongodump` (MongoDB Database Tools).
- A restore needs the same `FIELD_ENCRYPTION_KEY`. Store it separately from the backups.
- Planned schedule: daily at 02:00 Asia/Manila, 14 days on the host plus a weekly off-host copy kept 12 weeks. Scheduling is still open (Bloom action). Wrap the script in `timeout 30m` and alert on non-zero exit, because mongodump retries for minutes against an unreachable host.
- A restore drill on the dev DB passed on 2026-12-05 (`docs/security.md`). Repeat on staging before go-live and monthly during the parallel run.

## Rollback

- App: redeploy the previous release through Emergent.
- Data: restore the pre-release archive into a new database, check it, then switch `DB_NAME`. Never restore over the live database without `--force` and a fresh backup.
- Website: promote the previous Vercel deployment. Mobile: publish the previous EAS Update, or pull the build in the store consoles.

## Security controls to keep intact

Bcrypt passwords with a 5-failure, 15-minute lockout; TOTP MFA; HS256 JWT with `token_version` revocation; separate portal tokens; security headers on every response (`core/headers.py`); CORS without credentials; upload allow-list and size caps; audit of every write and sign-in; formula-injection guard on exports; AI redaction. Open items (encryption at rest on Emergent MongoDB, external pen test) are in `docs/security.md`.

## Capacity and load test

- Target (PLT-09): up to 500 users, 125 to 150 online. Tested at 150 concurrent users for 5 minutes on one uvicorn process: p50 15 ms, p95 180 ms, p99 630 ms overall; the CEO view was the slowest (p50 200 ms). Numbers are from a shared laptop and pessimistic.
- Re-run (staging copy only, needs `DEMO_LOGIN=true`):

```bash
cd backend && .venv/bin/pip install -r ../loadtest/requirements.txt
DEMO_LOGIN=true JOBS_ENABLED=false .venv/bin/python -m uvicorn server:app --port 8021 &
.venv/bin/locust -f ../loadtest/locustfile.py --host http://localhost:8021 --headless -u 150 -r 15 -t 5m --csv ../loadtest/results/run --only-summary
```

- Sizing advice: at least 1 vCPU and 1 GB RAM for the API, MongoDB in the same region, and `--workers 2` if Emergent allows it (jobs use per-job locks and the rule cache is per process with a 2 second window). Whether Emergent allows multiple workers is unconfirmed.
- Hot spots already fixed: per-serial ticket queries, per-ticket rule reads (now cached 2 s), the unread-count poll (new index), the dashboard projection. Not changed: the CEO P&L aggregate over journal entries and unanchored regex customer search.

## Still waiting on client inputs

M365 admin consent, messaging business accounts, current-system access and exports (PLT-10, INT-03), a speech-to-text provider, BSP rate feed confirmation, website content and domain, the Anthropic account in JB Elite's name, store accounts, and the placeholder rulebook. Tracked in `docs/CLIENT-BLOCKERS.md`.
