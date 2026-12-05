# JB Elite One system map

Paste this whole file into a fresh Claude session to get oriented. It describes every process in JB Elite One, how they call each other, and what is live, mock or dead. Verified against the code on 2026-12-05. Longer prose docs live in `docs/handbook/developer/`.

**Legend:** LIVE runs in production paths. MOCK is the default adapter and the real one is a stub or unproven. STUB raises `NotImplementedError` outside mock. DEAD is unwired.

## Overview flow

```
Staff browser (React, /api)      Customer portal (/portal/*, own token)      Mobile (Expo)      Website (Next, static)
        |                                 |                                      |                   |
        +---------------------------------+------------- HTTPS /api -------------+-------------------+
                                                         |
                  FastAPI app (backend/app/main.py): CORS > security headers > audit > idempotency
                                                         |
          +----------------+----------------+------------+-------------+------------------+
          |                |                |                          |                  |
     modules/<m>/      core/ (auth, rbac,   ai/gateway + llm      integrations/*       APScheduler jobs
     router+service    audit, approvals,    (mock default)         (adapters, mock)     (in process, Mongo lock)
          |            seq, files, jobs)         |                          |                  |
          +----------------+----------------+----+--------------------------+------------------+
                                            MongoDB (Motor)
```

## Subsystems at a glance

| Subsystem | Where | Status |
|---|---|---|
| App factory and middleware | `backend/app/main.py`, `server.py` | LIVE |
| Core platform | `backend/app/core/` | LIVE |
| Business modules (30) | `backend/app/modules/` | LIVE |
| AI gateway and models | `backend/app/ai/` | LIVE gateway, MOCK provider by default |
| Rules engine and authority matrix | `backend/app/rules/` | LIVE, seeded values are PLACEHOLDER |
| Integration adapters | `backend/app/integrations/` | mostly MOCK or STUB |
| Scheduled jobs | `core/jobs.py` plus per-module `jobs.register` | LIVE |
| Staff web app | `frontend/` | LIVE |
| Customer portal | `frontend/src/pages/portal/` | LIVE |
| Mobile app | `mobile/` | LIVE (web build used for tests) |
| Public website | `website/` | LIVE (static export, Vercel preview) |
| Tests and ops | `tests/`, `e2e/`, `loadtest/`, `backend/scripts/` | LIVE |
| Docs mirror | `docs/handbook/`, `scripts/buildin_*.py` | LIVE |

## Backend app and core

- `server.py` only calls `create_app()` in `app/main.py`. That builds `APIRouter(prefix="/api")`, `GET /api/health` (pings Mongo, 503 when down) and registers every module router.
- Middleware, outermost first: CORS (no credentials, bearer tokens), `core/headers.py` security headers, `core/audit.py` request audit, `core/idempotency.py` (Idempotency-Key replay, TTL index).
- Lifespan: `core/startup_checks.enforce()` (non-demo refuses dev secrets), `ensure_indexes()`, `seed_all()` (`app/seed/*`), `jobs.start()`.
- `core/`: `auth.py` and `security.py` (JWT, lockout, `portal_user`), `rbac.py` (`require(module, action)`), `approvals.py` (`request`, `sweep`), `seq.py` (document numbers), `files.py` (GridFS), `jobs.py` (APScheduler, per-job Mongo lock, `JOBS_ENABLED`), `money.py`, `fx.py`, `dates.py` (always `local_today()`), `export.py`, `notifications.py`.
- Rule: `core`, `ai`, `rules` and `integrations` never import `app.modules` (grep confirmed). Modules register indexes through `modules/indexes.py`.

## Modules (`/api/<prefix>`)

| Module | Prefix | Notes |
|---|---|---|
| auth, admin | `/auth`, `/admin` | users, roles, MFA |
| sales | customers, `/opportunities`, quotations | `pricing.py` has no router |
| inventory | `/inventory` | `stock.py` is the only way stock changes |
| purchasing | `/purchasing` | receiving, `service.py`, `supplier_intel.py` |
| logistics | `/logistics` | orders, `tracking.py` |
| comms | `/comms` | inbox, rfq, routing, suppliers, replies |
| support | `/support` | Teams agent loop, tools, matrix, webhook |
| field | `/field` | visits, matching, insights |
| finance | `/finance`, `/finance/bank` | ledger, invoices, collections, reports, analyst, hooks |
| expenses | `/expenses` | claims, advances, AI checks |
| hr | `/hr`, `/hr/me` | employees, payroll, statutory (PLACEHOLDER), talent |
| kpi | `/kpi`, `/kpi/commissions` | dashboards, commission runs |
| service | `/service` | tickets, dispatch, workorders, pm, sla, machine_ai |
| intel | `/intel` | forecast, scorecards, cross-sell, briefs, competitors, markets |
| dashboard | (CEO views) | ceo, digest, advisor, reports |
| portal | `/portal` | access, views (every query filters by `customer_code`) |
| marketing, public | `/marketing`, `/public` | Bloom webhook and leads, website inquiry |
| devices, location | `/devices`, `/location` | Expo tokens, consent, pings |
| help | `/help` | guides in `help/guides/*.md`, search, ask |
| approvals, ai, export, imports, files, fx, notifications, meta | one each | shared plumbing |

## Cross-module seams

- Money into the books: only `finance/hooks.py` (`so_created`, `so_delivered`, `payment_recorded`, `goods_received`, `supplier_invoice_changed`, `expense_approved`); the `finance_sync` job catches missed postings. Journal entries only via `finance/ledger.post`.
- Pay inputs: expenses, KPI commissions and advances queue `payroll_inputs` through `hr/inputs.py`; `hr/payroll.py` consumes them.
- Stock: `inventory/stock.py` is used by sales, purchasing, service and dashboard.
- Approvals: `core/approvals` is used by quotations, purchasing, expenses, hr, kpi, finance and service PM.
- Other imports: comms uses logistics, purchasing.service and sales.quotations; field and sales import each other; portal uses logistics, sales, service, support; support uses logistics and service; marketing uses comms and sales; public uses marketing.

## AI and rules

- `ai/gateway.py`: every AI action passes here. Always-human actions, confidence routing, audit of every decision, `@gateway.on_resolved(action)` for side effects.
- `ai/llm.py`: single model call wrapper (usage, failure log, redaction). `ai/provider.py`: `AI_PROVIDER=mock` (default) or `claude`. `ai/transcribe.py`: mock only.
- `ai/mock_*.py` are the deterministic stand-ins used under mock. Every answer returns `sources` citing real records.
- `rules/`: versioned rules in `db.rules`; `rules/authority.py` holds approver chains by amount.

## Integrations (`integrations/*`)

| Adapter | Mode env | Status |
|---|---|---|
| m365 (mail, Teams) | `M365_MODE=mock\|graph` | MOCK default, `graph.py` real but unproven |
| bloom (CRM, marketing) | `BLOOM_MODE=mock\|live` | MOCK, `live.py` STUB |
| push | `PUSH_MODE=mock\|expo` | MOCK default, Expo path is real |
| fx | `FX_SOURCE=mock\|bsp` | MOCK, `bsp.py` STUB |
| couriers | `COURIER_MODE` | MOCK only |
| banks, market, payroll_tools | by name | MOCK only, others raise |
| machines | parsers plus samples | layouts PLACEHOLDER |
| messaging | email via M365 or `outbox` collection | LIVE |
| existing_data | none | DEAD, empty `SOURCES`, `existing_data_sync` does nothing |

## Scheduled jobs (in the API process, locked in Mongo)

Every 1 to 30 minutes: `support_retry`, `email_poll`, `visit_reminders`, `service_sla_check`, `approval_sweep`. Hourly: `reservation_expiry` (:05), `courier_tracking_sweep` (:20), `delay_check` (:45). Daily: `hr_attendance_close` 00:45, `finance_sync` 01:30, `trial_balance` 01:45, `existing_data_sync` 02:00, `kpi_commission_draft` 02:15, `deal_matching` 02:30, `market_data_sweep` 05:45, `expense_liquidation` 06:15, `finance_analyst` 06:30, `service_pm_schedule` 06:30, `service_contract_renewals` 07:00, `hr_cert_expiry` 07:15, `collection_reminders` 08:00, `quote_follow_ups` 09:00, `customer_updates` 10:00, `ceo_daily_digest` 19:00, `competitor_visit_sweep` 19:15, `forecast_snapshot` 23:40. Twice daily: `fx_rates`, `reorder_sweep`. Weekly: `supplier_performance_check` (Mon 06:15).

## Frontend (staff app)

- `src/index.js` then `src/App.js` (BrowserRouter). Public: `/login`, `/mfa-setup`, `/portal/*`. Everything else sits under `<Protected>`; module routes wrap `<Guard module=...>`.
- `components/layout/nav.js` (MODULE_META) feeds `Sidebar.jsx`; `AppShell.jsx`, `CommandPalette.jsx`, `NotificationBell.jsx` complete the shell.
- `lib/api.js`: axios on `${REACT_APP_BACKEND_URL}/api`, Bearer from `localStorage jb_token`; 401 goes to login, 403 `mfa_setup_required` goes to `/mfa-setup`. `lib/auth.jsx` is the auth context.
- `pages/<module>/` per module; `components/biz.jsx` shared widgets; `components/ui/index.jsx` wraps shadcn; `DataTable.jsx`, `MapView.jsx`, `SearchPicker.jsx`.
- Embeds: `components/connect/ConnectModal.jsx`, `components/bloom/BloomEmbed.jsx` (need `REACT_APP_CONNECT_EMBED_URL`, `REACT_APP_ENGAGE_EMBED_URL`).
- Possibly dead: `pages/ModulePlaceholder.jsx` (route `m/:key`). Demo login buttons only with `DEMO_LOGIN=true`.

## Customer portal

`pages/portal/Portal.jsx` is its own shell and session (token key `jb_portal_token`, tokens carry `typ: "portal"`). Pages: AuthPages, Orders, Pricing, Machines, Tickets, Users. Staff routes reject portal tokens and the reverse.

## Mobile (`mobile/`, Expo)

`src/app/_layout.tsx`, `login.tsx`, `settings.tsx`, `sync.tsx`; tabs in `(tabs)/`: Today (index), visits, expenses, jobs, approvals, alerts. Offline writes go through `lib/outbox.ts` with a client UUID as the Idempotency-Key. `features/push/` registers Expo tokens; `features/location/` handles consent and work-hours pings. Web exports `dist`, `dist-qa`, `dist-service` feed the e2e mobile specs.

## Website (`website/`, Next.js static)

Pages in `app/` (home, about, contact, services, products). Copy in `content/*.ts`. `components/InquiryForm.tsx` and `lib/inquiry.ts` POST to `/api/public/inquiry`, which feeds the Marketing leads queue (source `website`). Static export is staged on a Vercel preview until the client domain.

## Tests, ops and docs

- `tests/` (pytest, about 55 files, run against the live backend), `e2e/tests/` (Playwright, per-module specs and `p1` to `p8a` flows, plus website and mobile specs), `loadtest/locustfile.py`, `backend/scripts/` (backup, restore, verify, `reset_*`).
- Possible leftovers: `tests/backend_test.py`, `p1_helpers.py`; committed build output (`frontend/build`, `website/out`, `mobile/dist*`).
- Deploy: Emergent runs `backend/` and `frontend/` only (uvicorn `server:app` :8001, CRA :3000, MongoDB); `mobile/` and `website/` are ignored. No git remote is configured.
- Docs: `docs/handbook/` plus the in-app guides mirror to Buildin with `scripts/buildin_sync.py` and `scripts/buildin_push.py`.
