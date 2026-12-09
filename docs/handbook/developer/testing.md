# Testing

The API suite (pytest), the browser suite (Playwright), mobile unit tests, the QA agent, and the traps that make runs flaky.

Both suites run against live servers and a shared dev database. Start the backend and frontend first ([local-setup.md](local-setup.md)).

## API suite

- Location: `tests/` at the repo root (48 files), config in `tests/conftest.py`. Run from the repo root: `backend/.venv/bin/python -m pytest tests`.
- Count: 574 tests collected on 2026-12-05. `CLAUDE.md` still says 559 and `docs/security.md` says 497 (older runs); trust the collect count.
- The suite calls the live API (`BACKEND_URL`, default `http://localhost:8001`) with `requests`, plus a few in-process tests that import `backend/app` helpers.
- Signing in uses the seeded demo users and `SEED_ADMIN_PASSWORD` (read from env; code has a dev default).

| Area | Files |
|---|---|
| P0 platform | `test_auth`, `test_rbac`, `test_audit`, `test_approvals`, `test_admin`, `test_export`, `test_import`, `test_fx`, `test_notifications`, `test_dashboard` |
| P1 | `test_sales`, `test_quotations`, `test_inventory`, `test_purchasing`, `test_p1_flow` |
| P2 | `test_comms`, `test_support`, `test_provider`, `test_ai_gateway` |
| P3 | `test_field` |
| P4 | `test_finance` |
| P5 | `test_expenses`, `test_hr`, `test_kpi` |
| P6 | `test_service`, `test_service_ops`, `test_qa_p6_regressions` |
| P7 | `test_forecast`, `test_machine_ai`, `test_intel`, `test_ceo`, `test_qa_p7_regressions` |
| P8 | `test_portal`, `test_marketing`, `test_public` |
| P9 and P10 | `test_mobile_api`, `test_help`, `test_security`, `test_ai_protection` |
| QA regressions | `test_qa_ops_fixes`, `test_qa_platform_fixes`, `test_qa_final_p0p5`, `test_qa_final_fixes`, `test_audit_fixes` |

`test_security.py` walks every route and fails on an unlisted public route, so a new public endpoint needs an allow-list entry.

## E2E suite

- Location: `e2e/` (Playwright on installed Chrome, `channel: "chrome"`), 40 spec files, 354 tests listed on 2026-12-05 (`CLAUDE.md` says 351). Run: `cd e2e && npx playwright test`.
- One worker, not parallel, because every test shares one dev database. Projects: `desktop` (everything except `@mobile`) and `mobile` (Pixel 7, `@mobile` only).
- Needs both servers and `DEMO_LOGIN=true`. Override URLs with `E2E_WEB_URL`, `E2E_API_URL`, `E2E_SITE_URL`, `E2E_MOBILE_URL`, `E2E_MOBILE_SERVICE_URL`.
- Feature IDs go in test titles. Flow specs drive a path through the UI end to end: `p1-flow` (RFQ to delivery) through `p8a-flow` (portal and leads).
- `website.spec.js` runs against the website (default :3012). `mobile-field.spec.js` and `mobile-service.spec.js` run against the mobile web build; use `--trace=off`.
- Field specs fake GPS with Playwright `geolocation`. Add specs for each new phase in `e2e/tests/`.

> **Warning** Keep the Mac awake for a full run (`caffeinate -i npx playwright test ...`). Sleeping mid-run causes timeouts.

## Mobile tests

`cd mobile && npx jest` (15 test files in `mobile/__tests__/`), `npx tsc --noEmit`, `npx expo-doctor`. Push and location need the device checklist in `mobile/README.md`.

## QA agent

`.claude/agents/qa-tester.md`: ask for "qa-tester on P1" or on feature IDs. It runs the matching specs, explores the rest in Chrome and reports bugs with steps and evidence. It does not fix code.

## Traps and flaky tests

- **Event loop.** In-process tests (race checks with `asyncio.gather`) must use the session `run` fixture from `tests/conftest.py`. Motor binds to the first loop, so never `asyncio.run` or create a loop in a test.
- **Dev DB grows.** Tests leave rows (customers pass 700, `rep.ph` has hundreds of open tasks). Specs search or filter by unique names instead of scanning lists. Pickers must search server-side.
- **Seed dates age.** Seed dates are relative to the seeding day, so a week or two later "this month" demo rows move. Tests must clean up or search for what they need.
- **MFA flake.** The P0 MFA E2E test can flake on a TOTP time-window boundary; re-run before chasing it.
- **Contacts and Teams.** A contact holds one Teams link; tests unlink (`POST /api/support/contacts/{id}/unlink-teams`) before linking.
- **Public inquiry caps.** Tests send a unique `X-Forwarded-For`.
- **INT-07 E2E** refreshes the newest open shipment with a tracking number and can mark an old dev shipment delivered. Dispatch tests create throwaway `svc-eng-*@jbelite.demo` engineers (deactivated afterwards).
- **`p5-flow.spec.js`** pays QA Tester one off-cycle payroll slot per run; after about 26 runs, reset P5.
- **Shared Chrome profile.** Parallel agents swap login tokens; use separate origins (localhost vs 127.0.0.1).
- **Mock AI.** Tests assume `AI_PROVIDER` is mock.

## Seed reset scripts

Run from `backend/`: `.venv/bin/python -m scripts.<name>`. They wipe a phase's data so its seed reruns on the next backend start. Dev only.

| Script | Wipes |
|---|---|
| `reset_finance` | P4 finance (seed runs when `journal_entries` is empty) |
| `reset_p5` | HR, payroll, expenses, KPI and the journal entries and approvals P5 created |
| `reset_p6` | Service data (seed marker `p6` on tickets) |
| `reset_p7` | Forecast, machines, intel (markers `seed_runs` `p7_*`) |
| `reset_p8a` | Portal and marketing (`p8a_*`) |
| `demo_reset` | Everything: drops the database and rebuilds a clean demo (dev and demo databases only, guarded; see [local-setup.md](local-setup.md)) |
| `backfill_places` | Not a wipe: adds place labels to old clock-ins and posts |

P1 seeds when `customers` is empty, P2 when `messages` is empty, P3 when `visits` is empty. To reseed those, drop the database.

## Load test

`loadtest/locustfile.py` (Locust 2.48, separate `loadtest/requirements.txt`). See [deploy-and-ops.md](deploy-and-ops.md).
