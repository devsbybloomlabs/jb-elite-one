# Architecture

How JB Elite One is put together: one FastAPI API and one React app on a shared MongoDB, plus a mobile app and a static website that sit beside them.

## Overview

- `backend/`: FastAPI app built by `create_app()` in `backend/app/main.py`; `backend/server.py` is the thin Emergent entry (`uvicorn server:app`). Every route lives under `/api`. Motor is the database layer. APScheduler runs jobs in the same process.
- `frontend/`: React (CRA with craco, Tailwind). One single-page app serves the staff platform and the customer portal (`/portal/*`).
- `mobile/`: Expo SDK 58 app for field staff. `website/`: Next.js static export. Both are ignored by Emergent.
- MongoDB: database name from `DB_NAME`. Document files live in GridFS (bucket `files`), so no outside storage is needed.

```mermaid
flowchart LR
  S[Staff browser] --> F[React app<br/>frontend/]
  C[Customer browser] -->|/portal/*| F
  F -->|axios, Bearer token| A[FastAPI /api<br/>backend/app/main.py]
  MO[Mobile app<br/>mobile/] -->|Bearer + Idempotency-Key| A
  W[Website<br/>website/] -->|POST /api/public/inquiry| A
  A --> M[(MongoDB + GridFS)]
  A --> AI[AI gateway and llm.py<br/>Claude or mock]
  A --> I[Adapters<br/>M365, Bloom, push, banks,<br/>couriers, market, machines]
  SCH[APScheduler<br/>same process] --> A
  I -->|webhooks| A
```

## Deployment shape

| Part | Folder | Command and port | Host |
|---|---|---|---|
| API | `backend/` | `uvicorn server:app`, :8001 | Emergent |
| Web app | `frontend/` | `yarn start` (craco), :3000 | Emergent |
| Mobile | `mobile/` | Expo / EAS | TestFlight and Play via EAS |
| Website | `website/` | `yarn dev`, :3012 | Vercel preview, then client domain |

`GET /api/health` pings MongoDB and returns the release label from `backend/version.py` (503 `degraded` when the database is down). Details in [deploy-and-ops.md](deploy-and-ops.md).

## Request path

Middleware order, outermost first (see `create_app`): CORS, security headers, audit request middleware, idempotency middleware. Then a route runs its dependencies: `current_user` (staff JWT) or `portal_user` (customer JWT), then `require(module, action)` from `core/rbac.py`.

```mermaid
sequenceDiagram
  participant Client
  participant MW as Middleware
  participant R as Router
  participant D as MongoDB
  Client->>MW: request (Bearer, optional Idempotency-Key)
  MW->>R: headers, audit, idempotency replay check
  R->>R: current_user, require(module, action), scope_filter
  R->>D: query or conditional update
  R->>D: audit.log (before and after)
  R-->>Client: JSON
```

## Modules by phase

| Phase | Backend modules (`backend/app/modules/`) | What it adds |
|---|---|---|
| P0 | `auth`, `admin`, `meta`, `notifications`, `approvals`, `export`, `imports`, `files`, `fx`, `dashboard`, `ai` | Login and MFA, roles, rules, audit, approvals, FX, import and export |
| P1 | `sales`, `inventory`, `purchasing`, `logistics` | Customers, pipeline, quotations, stock, POs, receiving, shipments |
| P2 | `comms`, `support` | Email inbox pipeline, Teams support agent |
| P3 | `field` | Visits, GPS check-in, minutes, deal matching, map |
| P4 | `finance` | Ledger, invoices, collections, bank, statements |
| P5 | `expenses`, `hr`, `kpi` | Claims, payroll, attendance, commissions |
| P6 | `service` | Tickets, dispatch, work orders, PM, contracts |
| P7 | `intel`, `service/machine_ai.py`, `purchasing/supplier_intel.py`, `logistics/tracking.py`, `dashboard` | Forecast, competitors, machine AI, CEO view |
| P8a | `portal`, `marketing` | Customer portal, Bloom leads and credits |
| P8b | `public` and `website/` | Website inquiry endpoint, static site |
| P9 | `devices`, `location`, `core/idempotency.py` | Push, background location, offline writes |
| P10 | `help` | Staff guides and "ask how to" |

Frontend pages mirror this under `frontend/src/pages/<module>/`. RBAC modules (one tab each) are listed in `core/rbac.py` `MODULES`: dashboard, sales, field, inventory, purchasing, logistics, finance, expenses, hr, kpi, service, intel, marketing, comms, support, ai, approvals, admin.

## Cross-cutting rules

- **Scoping.** Business documents carry `company_id`, `country` and `currency`; lists add `scope_filter(user)`. Companies are JBE-PH, JBE-TH, JBE-SG, JBE-US.
- **Money.** Integer minor units plus a currency code (`core/money.py`). Conversion goes through `core/fx` at BSP reference rates; every converted figure records its rate date.
- **Ledger.** Journal entries are immutable and balanced; only `finance/ledger.post` writes them. Corrections are reversals.
- **Races.** Money-moving state changes are single conditional updates. Stock reservations use one conditional `update_one` per location.
- **Audit.** Every write and every AI action goes to `audit_log` through `core/audit.py`.
- **Dates.** Always `core/dates.local_today()` (company time zone), never `date.today()`.

## Module seams

Modules never import another module's router. They talk through small service files, listed in [backend.md](backend.md#module-seams). Core never imports `app/modules`; module indexes register through `core/db.register_indexes`.

```mermaid
flowchart TD
  SALES[sales/quotations.create_draft] --> STOCK[inventory/stock.reserve]
  COMMS[comms/inbox.automate] --> SALES
  COMMS --> PUR[purchasing/service.apply_supplier_update]
  COMMS --> TRK[logistics/tracking.from_message]
  EXP[expenses] --> INP[hr/inputs queue]
  KPI[kpi] --> INP
  INP --> PAY[hr payroll]
  EXP --> FH[finance/hooks]
  PAY --> FH
  SALES --> FH
  FH --> LED[finance/ledger.post]
  SVC[service] --> DIG[dashboard digest]
  FC[intel/forecast.forecast_totals] --> CEO[dashboard/ceo]
  PORTAL[portal] --> PIPE[sales/pipeline.new_opportunity]
  PORTAL --> TKT[support/tools.create_ticket]
```

## Data flow examples

- **RFQ to quote.** `email_poll` stores a message once by external id, matches the sender, categorises it, then `comms/inbox.automate` turns an RFQ into a draft quotation, which reserves stock. A person always sends the reply.
- **Delivery to books.** Logistics marks delivery, `finance/hooks.so_delivered` posts through `ledger.post` (idempotency key per source document). A failed hook never blocks the source document; the nightly `finance_sync` job retries.
- **Mobile write.** The app queues the write in its outbox, sends it with an `Idempotency-Key`, and the middleware stores the first answer for 7 days so a retry never applies twice.

## Synthetic data

The seed (`backend/app/seed/`) models a semiconductor test-equipment distributor with four entities. Each seeder runs only when its collection is empty (P7 and P8a slices rerun until they report seeded). Client data arrives through `templates/import/` and `backend/app/importers`. See [testing.md](testing.md) for reset scripts.
