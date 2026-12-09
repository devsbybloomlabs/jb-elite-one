# Product overview

JB Elite One is the ERP and AI platform Bloom DevLabs is building for JB Elite, a distributor of semiconductor test equipment and spare parts with entities in the Philippines, Thailand, Singapore and the USA. It connects sales, stock, purchasing, logistics, finance, HR and payroll, service, intelligence and a CEO view on one shared database, with a customer portal, a Teams AI agent, phone apps and a public website. Go-live is about Dec 21, 2026.

> **Warning** All figures in the system are synthetic demo data until JB Elite sends its exports. Nothing is deployed to staging or production yet (see [go-live path](#go-live-path)).

Stack: `backend/` (FastAPI, Motor, MongoDB) and `frontend/` (React with CRA and craco, Tailwind, shadcn/ui), plus `mobile/` (Expo SDK 58) and `website/` (Next.js static export). Scope comes from `JB_Elite_Final_Scope_of_Work - For Angelo.pdf` (Schedules A, B, E and Annex B-1). Deploy target is Emergent for `backend/` and `frontend/`.

## Who uses it

Roles are seeded in `backend/app/seed/roles.py` and are placeholders until JB Elite confirms its org chart. Each role grants actions per module at one of three levels: LEAD (view, create, edit, approve, export), WORK (view, create, edit, export) or VIEW.

| Audience | What they do | Where |
| --- | --- | --- |
| Super admin (Bloom support, JB Elite IT) | Users, roles, rules and PLACEHOLDER values, feature flags, jobs, audit, AI usage | Sidebar Super Admin |
| CEO | Reads every business module, approves, sees the CEO dashboard, digest and Ask the AI | Dashboard, Approvals |
| Finance manager, accountant | Invoices, receipts, bank matching, journals, statements, payroll sign-off | Finance, Expenses, HR |
| Sales manager, sales rep | Customers, pipeline, quotations, field visits, marketing leads, forecast | Sales & CRM, Field Sales, Marketing, Intelligence |
| Purchasing manager, officer | Purchase requests and orders, receiving, stock, supplier scorecards | Purchasing, Inventory |
| Logistics manager, officer | Orders to delivery, shipments, carrier tracking, proof of delivery | Logistics |
| Service manager, field service engineer | Tickets, dispatch, work orders, reports, maintenance, machine data | Service, mobile app |
| HR officer | Employees, attendance, leave, payroll runs, recruitment | HR & Payroll |
| Staff | Own expenses, own HR record, approvals they are assigned | Account (My work), Expenses |
| Customers (portal users) | Own orders, quotes and RFQs, machines, tickets, company users (by portal role) | `/portal/*` |
| Website visitors | Browse and send a contact or RFQ form | `website/` |

Role names and the modules each can open are in the [admin guide](../admin-guide/README.md). The first sign-in steps for staff are in [getting started](../help-center/getting-started.md).

## Modules

Each module is a tab in the web app, a router under `/api/<module>` and an RBAC module key. Details of the code layout are in the [developer handbook](../developer/README.md).

| Group | Modules | Phase |
| --- | --- | --- |
| Platform | Auth and MFA, RBAC, super admin, audit, notifications, rules engine and authority matrix, FX, export, importer | P0 |
| Order to cash | Sales & CRM (customers, pipeline, pricing, quotations), Inventory, Purchasing, Logistics | P1 |
| AI communications | Inbox and Tasks (email pipeline), Client Support (Teams agent), AI Assistant (review queue, usage) | P2 |
| Field | Field Sales (visits, minutes, heat map, PO matching, targets) | P3 |
| Money | Finance (ledger, invoices, collections, bank, statements, consolidation) | P4 |
| People | Expenses, HR & Payroll, KPI & Commissions | P5 |
| Service | Service (tickets, dispatch, work orders, PM, contracts, machine AI) | P6, P7 |
| Insight | Intelligence (forecast, cross-sell, competitors, markets, briefs), CEO Dashboard | P7 |
| Customers | Customer portal, Marketing (BloomEngage and BloomConnect embeds, leads, credits) | P8a |
| Public | Website and `POST /api/public/inquiry` | P8b |
| Mobile | Expo app, devices, location, idempotent writes | P9 |
| Support | Help center, backups, security tests, runbook | P10 |

## Build phases

Plan in `docs/plan/README.md`; one checklist file per phase in `docs/plan/`. Status below is from the checklists as read on 2026-12-05.

| Phase | Dates (2026) | Scope | Status |
| --- | --- | --- | --- |
| P0 Foundation | Nov 25 to 27 | Auth, MFA, RBAC, super admin, audit, notifications, rules, FX, export, importer | Built; 3 of 16 IDs open (PLT-05, PLT-10, INT-03) |
| P1 RFQ to Delivery | Nov 27 to Dec 3 | RFQ, quotation, PO, delivery | Done, 26 of 26 |
| P2 AI Comms and Teams agent | Dec 1 to 5 | Email sorting, draft quotes, Teams agent on mock M365 | Built; 6 of 25 open (COM-01, COM-07, TMS-01, TMS-07, INT-01, INT-02) |
| P3 Field Sales | Dec 3 to 6 | Check-in, recording, minutes, PO matching, heat map | Built; SAL-08 open (speech-to-text provider) |
| P4 Invoice to Ledger | Dec 4 to 9 | Invoice to GL to statements, consolidation | Done, 12 of 12 |
| P5 Expenses, HR, KPI | Dec 7 to 11 | Expense to approval to payroll to GL, commissions | Done, 24 of 24 |
| P6 Service | Dec 9 to 12 | Ticket to dispatch to work order to digest | Done, 13 of 13 |
| P7 Intelligence and CEO | Dec 11 to 16 | Forecast, machine AI, competitors, CEO view | Done, 37 of 37 |
| P8a Portal and Marketing | Dec 5 to 8 | Portal by email domain, Bloom embeds and CRM sync | Done, 11 of 11 |
| P8b Website | Dec 12 to 16 | Static site, inquiry form | Built; WEB-03, WEB-04 open (content, domain) |
| P9 Mobile | Dec 5 to 18 | Expo app, push, offline, background GPS | Built; MOB-07 open (store accounts) |
| P10 Hardening | Dec 16 to 20 | Load, security, backups, docs, runbook | Built; MOB-02, AI-10 open |

All phases were built between Nov 28 and Dec 5, 2026 (git history), most of them ahead of the planned dates above, and P0 a few days after its window. Every open ID waits on a client input or an account, never on build work. See [client blockers](client-blockers.md).

Latest recorded test run (`docs/plan/phase-10-hardening.md`): 559 API tests and 351 Playwright tests (350 passed, 1 skipped), local only. Not yet run on staging.

## Feature-ID coverage

Annex B-1 IDs appear in exactly one phase each (`docs/plan/README.md`). The phase files list 188 checklist lines.

| State | Count | Notes |
| --- | --- | --- |
| Ticked `[x]` | 173 | Built and tested locally, some on mock adapters |
| Open `[ ]` | 15 | All marked as waiting on a client input or account |

The 15 open IDs: PLT-05, PLT-10, INT-03, SAL-08, COM-01, COM-07, TMS-01, TMS-07, INT-01, INT-02, WEB-03, WEB-04, MOB-02, MOB-07, AI-10.

Phase prefixes: PLT platform, SAL sales, PUR purchasing, LOG logistics, FIN finance, EXP expenses, HR, KPI, SVC service, MAI machine AI, FCT forecast, CMI competitors, CEO dashboard, CSX customer portal, MKT marketing, WEB website, MOB mobile, COM comms, TMS Teams, INT integrations, AI, SUP support.

> The phase table totals (for example 10 for P8a, 7 for P3) differ by one from the number of checklist lines in two phase files. Treat the checklist files as the source of truth.

## Mock vs live

Every external system sits behind an interface in `backend/app/integrations/<name>/` with a mock and, where built, a real adapter chosen by an env var. Mock is the default everywhere, and seeds and tests always run on the mock.

| Area | Switch | Today | To go live |
| --- | --- | --- | --- |
| AI model | `AI_PROVIDER` (mock or claude) | Deterministic keyword mock; Claude adapter built | Key in JB Elite's own account (AI-10) |
| Microsoft 365 mail and Teams | `M365_MODE` (mock or graph) | Mock; Graph adapter written but unproven (`integrations/m365/graph.py`) | Admin consent on JB Elite's tenant |
| Messaging (WhatsApp, Viber, WeChat) | none | Mock channel adapter feeds the inbox | Build each adapter, connect accounts |
| BloomEngage and BloomConnect | `BLOOM_MODE` (mock or live) | Mock adapter, signed webhook built | Real key, webhook secret and embed URLs |
| Push notifications | `PUSH_MODE` (mock or expo) | Mock records pushes per device | Expo account, APNs and FCM credentials |
| Speech-to-text | `TRANSCRIBE_PROVIDER` | Mock transcript | Provider chosen by JB Elite |
| BSP exchange rates | `FX_SOURCE` | Mock rate source | Confirm live BSP endpoint |
| Banks | adapter interface | Mock feed, CSV, Excel and OFX statement import | Real statement layouts |
| Couriers | adapter interface | Mock tracker, carrier email parsing | Carrier APIs or inbox routing |
| Market feed | adapter interface | Mock public-news feed | Approved licensed feed |
| Machine data | parser registry | One placeholder CSV layout per seeded model | One real parser per model |
| Payroll tools | adapter interface | Mock; parallel run takes a CSV register | Current payroll tool access |
| Existing systems | source interface | Sync job and interface only | Access to JB Elite's current systems |
| Maps | `REACT_APP_MAP_TILES_URL` | OpenStreetMap tiles (dev and demo only) | Google Maps, Mapbox or a paid host |

> Never write env var values in docs or tickets. Names only; values live in the host's secret settings.

## Go-live path

The full steps, with the account or client input each needs, are in `docs/runbook.md`. In short:

1. Create the GitHub repo under Bloom DevLabs (there is no `origin` yet), push `main`, add the Emergent deploy key.
2. Set staging settings (`MFA_ENFORCE`, real secrets, `CORS_ORIGINS` set to the app and website origins), deploy with the `emergent-update` skill, and check `GET /api/health`.
3. Deploy the website preview on Vercel (root dir `website`).
4. Build mobile apps with EAS and submit to TestFlight and Play internal.
5. Run the backup and restore drill on staging (`backend/scripts/backup.sh`, `restore.sh`, `verify_restore.py`).
6. Freeze feature merges from Dec 19. On Dec 21: import client data (PLT-10), create real users, turn `DEMO_LOGIN` off, take a backup, open access, hold a hypercare channel for the first week.
7. Parallel run (SUP-05) with weekly reconciliation until JB Elite confirms Full Transition in writing, no later than Jun 21, 2027.

Rollback: redeploy the previous Emergent release, restore the pre-release archive into a new database (never over the live one without `--force`), promote the previous Vercel deployment.

## What lives elsewhere

- Open client inputs: [client blockers](client-blockers.md).
- Why things are built the way they are: [decisions](decisions.md).
- Super admin tasks (users, roles, PLACEHOLDER rules, jobs): [admin guide](../admin-guide/README.md).
- Code layout, tests, deploy: [developer handbook](../developer/README.md).
- Staff how-to guides, FAQ and troubleshooting: [Help Center](../help-center/README.md), starting with [getting started](../help-center/getting-started.md).
- Source docs in the repo: `docs/architecture.md`, `docs/security.md`, `docs/ai-data-protection.md`, `docs/capacity-report.md`, `docs/training-plan.md`, `docs/feasibility-report.md`.
