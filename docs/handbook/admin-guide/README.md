# Overview and roles

Index of the internal guide to every staff module, grouped like the sidebar (JB Elite admins and managers, plus the Bloom DevLabs team).

Start with [getting started](../help-center/getting-started.md) for sign-in, MFA and the sidebar. Step-by-step how-tos for each module live in the Help Center (linked from every page below); this guide covers who can open what, where the code lives, which automations run and which approvals apply.

## Areas

| Guide | Sidebar label (section) | Route | RBAC module | What it covers |
|---|---|---|---|---|
| [sales.md](sales.md) | Sales & CRM (Sales) | `/sales` | `sales` | Customers, pipeline, price lists, quotations, equipment due |
| [field-sales.md](field-sales.md) | Field Sales (Sales) | `/field` | `field` | Visits, GPS check-in, AI minutes, heat map, PO matching, targets |
| [inbox-and-tasks.md](inbox-and-tasks.md) | Inbox & Tasks (Sales) | `/comms` | `comms` | AI email inbox, routing, draft replies, tasks, AI review queue |
| [client-support.md](client-support.md) | Client Support (Sales) | `/support` | `support` | Microsoft Teams agent, conversations, knowledge base |
| [marketing.md](marketing.md) | Marketing (Sales) | `/marketing` | `marketing` | BloomEngage and BloomConnect, leads queue, credits |
| [inventory.md](inventory.md) | Inventory (Operations) | `/inventory` | `inventory` | Stock, reservations, movements, reorder alerts |
| [purchasing.md](purchasing.md) | Purchasing (Operations) | `/purchasing` | `purchasing` | Requests, supplier RFQs, purchase orders, receiving, invoices |
| [logistics.md](logistics.md) | Logistics (Operations) | `/logistics` | `logistics` | Customer orders, shipments, tracking, proof of delivery, payments |
| [service.md](service.md) | Service (Operations) | `/service` | `service` | Tickets, SLA, dispatch, work orders, PM, contracts, machines |
| [finance.md](finance.md) | Finance (Finance) | `/finance` | `finance` | Receivables, payables, bank, ledger, statements, budget |
| [expenses.md](expenses.md) | Expenses (Finance) | `/expenses` | `expenses` | Claims, advances, petty cash, liquidation |
| [hr-payroll.md](hr-payroll.md) | HR & Payroll (People) | `/hr`, `/account/work` | `hr` | Employees, attendance, leave, payroll, recruitment, self-service |
| [kpi-commissions.md](kpi-commissions.md) | KPI & Commissions (Overview) | `/kpi` | `kpi` | KPI dashboards, funnel, commission runs, incentive report |
| [intelligence.md](intelligence.md) | Intelligence (Overview) | `/intel` | `intel` | Forecast, shortfalls, cross-sell, competitors, markets, briefs |
| [ceo-dashboard.md](ceo-dashboard.md) | CEO Dashboard (Overview) | `/dashboard` | `dashboard` | Headline numbers, digest, Ask the AI, management reports |
| [customer-portal.md](customer-portal.md) | n/a (staff side) | `/sales/customers/:code`, `/portal/*` | `sales` | How staff manage customer portal access |
| [system.md](system.md) | Super Admin (System) | `/admin` | `admin` | Users, roles, rules, approvals, audit, imports, jobs, AI usage |

Approvals (`/approvals`, module `approvals`) and the AI review queue (`/ai/reviews`, module `ai`) sit in the Overview section; both are covered in [inbox-and-tasks.md](inbox-and-tasks.md) and [system.md](system.md).

## Roles overview

Level key (from `backend/app/seed/roles.py`): LEAD = view, create, edit, approve, export. WORK = view, create, edit, export. VIEW = view. CEO = view, approve, export. DASH = view, export. Super Admin holds every action on every module (`{"*": ["*"]}`).

| Role (id) | MFA required | Modules and level |
|---|---|---|
| Super Admin (`super_admin`) | yes | everything, including `admin` |
| CEO (`ceo`) | yes | CEO level on every module except `admin`; Marketing is VIEW |
| Finance Manager (`finance_manager`) | yes | finance, expenses, hr, kpi, approvals LEAD; dashboard DASH; purchasing, logistics VIEW; ai, comms WORK |
| Accountant (`accountant`) | no | finance, expenses, ai, comms WORK; approvals VIEW |
| Sales Manager (`sales_manager`) | no | sales, field, marketing, intel, comms, support, approvals LEAD; dashboard DASH; kpi, inventory, logistics VIEW; expenses, ai WORK |
| Sales Representative (`sales_rep`) | no | sales, field, marketing, intel, comms, support, expenses, ai WORK; inventory, logistics VIEW |
| Purchasing Manager (`purchasing_manager`) | no | purchasing, inventory, comms, approvals LEAD; logistics, intel VIEW; expenses, ai WORK |
| Purchasing Officer (`purchasing_officer`) | no | purchasing, inventory, expenses, ai, comms WORK |
| Logistics Manager (`logistics_manager`) | no | logistics, comms, support, approvals LEAD; inventory, purchasing VIEW; expenses, ai WORK |
| Logistics Officer (`logistics_officer`) | no | logistics, expenses, ai, comms, support WORK; inventory VIEW |
| Service Manager (`service_manager`) | no | service, comms, support, approvals LEAD; kpi, inventory, intel VIEW; expenses, ai WORK |
| Field Service Engineer (`service_engineer`) | no | service, expenses, ai, comms, support WORK; inventory VIEW |
| HR Officer (`hr_officer`) | no | hr, approvals LEAD; kpi VIEW; expenses WORK |
| Staff (`staff`) | no | expenses WORK only (plus Account > My work for everyone) |

> The role hierarchy is a placeholder until JB Elite confirms its organisation chart (see `backend/app/seed/roles.py`). Edit it under Super Admin > Roles, see [system.md](system.md).

## How to read each page
- **Route**: the URL (source: `frontend/src/App.js` and each module's index file in `frontend/src/pages/<module>/`).
- **Roles**: who can open it, from the seed above. An admin can change any role, so treat this as the default.
- **Module**: the RBAC module key the API checks with `require(module, action)` (`backend/app/core/rbac.py`).
- **Automations**: scheduled jobs (`jobs.register` calls under `backend/app/modules/`). Times are in `TIMEZONE` (default `Asia/Manila`).
- **Approvals**: chains from the authority matrix (`backend/app/rules/authority.py`).

## Rules that apply everywhere
- Every write is audited and shows in Super Admin > Audit trail.
- A tab appears only when the role has `view` on the module and the module is not switched off in Feature flags. A switched-off module is closed in the API too.
- Lists respect company scope (`scope_filter`): users only see records of their companies.
- AI acts only within the automation matrix. Prices, discounts, payments, journals and new commercial commitments always need a person.
- A requester never approves their own request.
- Many values are PLACEHOLDER rules until JB Elite confirms them. See [system.md](system.md) and `docs/CLIENT-BLOCKERS.md`.

## Scheduler cheat sheet

Times are in `TIMEZONE` (default `Asia/Manila`). Jobs run in-process with a Mongo lock and only when `JOBS_ENABLED=true`. Source: `jobs.register` calls under `backend/app/modules/`. Run or check them in Super Admin > Jobs ([system.md](system.md#jobs)).

| When | Jobs |
|---|---|
| Every minute | `support_retry` |
| Every 5 min | `email_poll`, `visit_reminders` |
| Every 15 min | `service_sla_check` |
| Every 30 min | `approval_sweep` |
| Hourly | `reservation_expiry` (:05), `courier_tracking_sweep` (:20), `delay_check` (:45) |
| 00:45 / 01:30 / 01:45 | `hr_attendance_close`, `finance_sync`, `trial_balance` |
| 02:00 / 02:15 / 02:30 | `existing_data_sync`, `kpi_commission_draft`, `deal_matching` |
| 05:45 | `market_data_sweep` |
| 06:15 / 06:30 | `expense_liquidation`; `finance_analyst`, `service_pm_schedule` |
| 07:00 / 07:15 | `service_contract_renewals`; `hr_cert_expiry` |
| 07:30 and 13:30 | `reorder_sweep` |
| 08:00 / 09:00 / 10:00 | `collection_reminders`; `quote_follow_ups`; `customer_updates` |
| 09:15 and 18:15 | `fx_rates` |
| 19:00 / 19:15 | `ceo_daily_digest`; `competitor_visit_sweep` |
| 23:40 | `forecast_snapshot` |
| Mondays 06:15 | `supplier_performance_check` |

## Background reading
- [Security](../../security.md), [runbook](../../runbook.md), [architecture](../../architecture.md), [client blockers](../../CLIENT-BLOCKERS.md).
- Phone app for field staff: [mobile app guide](../help-center/mobile-app.md).
