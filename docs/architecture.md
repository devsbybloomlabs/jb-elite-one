# Architecture

JB Elite One Connected System: one web platform on one shared database, with a tab per module, a customer portal, a Teams AI agent, native mobile apps and a public website.

## Deployment shape (Emergent-compatible)

Emergent runs exactly two processes from its `/app` workspace, against managed MongoDB:

| Process | Folder | Command | Port | Notes |
|---|---|---|---|---|
| API | `backend/` | `uvicorn server:app` | 8001 | Every route under `/api`; `/api/health` returns the release label from `backend/version.py` |
| Web | `frontend/` | `yarn start` (CRA + craco) | 3000 | Internal platform + `/portal` customer portal in one app; talks to `REACT_APP_BACKEND_URL` |

Anything else in the repo is ignored by Emergent:

| Folder | What | Ships via |
|---|---|---|
| `mobile/` | Expo / React Native app | EAS → TestFlight / Play internal → stores (Bloom developer accounts) |
| `website/` | Public JB Elite site | Client domain (host decided at WEB-04) |
| `docs/`, `templates/`, `e2e/` | Plans, import templates, Playwright | n/a |

## Backend layout

```
backend/
  server.py            # thin entry: create_app() from app/, mounts /api
  version.py           # RELEASE label
  app/
    core/              # config, db, auth + MFA, rbac, audit, money, fx, files, jobs, events, notifications
    rules/             # rules engine: authority matrix, approval workflows, commission plans, lead times, SLA, cutoffs
    ai/                # gateway, automation matrix, confidence routing, injection guards, citations
    integrations/<x>/  # base.py interface, mock.py, real adapter; selected by env
    modules/<name>/    # router.py, models.py, service.py, tests/
    seed/              # deterministic synthetic dataset
    importers/         # Excel/CSV import + validation report
```

## Cross-cutting rules

- **Scoping.** Every business document carries `company_id`, `country` and `currency`. Routes declare `require(module, action)`. A shared scope filter restricts queries to the user's companies and countries.
- **Money.** Stored as integer minor units plus a currency code. Conversion goes through `core/fx`, which uses BSP daily reference rates (fetched by a job and stored with history). Every converted figure records its rate date.
- **Ledger guardrails (Mongo).** Journal entries are immutable and must balance on write. Corrections are reversals, never edits. Every posting has an idempotency key. Multi-document transactions are used where the cluster supports them. A nightly trial-balance check alerts on drift.
- **Audit.** Every write and every AI action is logged with who, what, when, why, and before/after values.
- **Jobs.** APScheduler runs in-process, and a Mongo leader lock stops duplicate runs if Emergent scales out. Jobs: BSP rates, follow-ups, 5-day customer updates, reminders, daily digest, SLA checks, liquidation cutoff, trial balance. Live since P1: `quote_follow_ups`, `reservation_expiry`, `reorder_sweep`, `customer_updates`, `delay_check`. P2: `email_poll` (every 5 min), `support_retry` (every minute). P3: `deal_matching` (nightly). P4: `finance_sync` 01:30, `trial_balance` 01:45, `finance_analyst` 06:30, `collection_reminders` 08:00. P5: `expense_liquidation` 06:15, `kpi_commission_draft` 02:15, `hr_attendance_close`, `hr_cert_expiry`.
- **Stock reservations (P1).** Availability = on hand minus reserved. A quotation reserves stock on save with one conditional `update_one` per location, so concurrent quotes can't promise the same units; reservations expire after `reservation_hold_days`, move to the sales order on customer PO, and are consumed on dispatch. Goods receipts re-reserve stock for orders waiting on it, oldest first.
- **Documents (P1).** Proof of delivery, proof of transfer and shipping documents are stored in MongoDB GridFS (`files` bucket), so Emergent needs no outside storage; downloads check module view access and company scope.
- **AI.** Every model call goes through `ai/gateway`, which:
  - enforces Sched. B Sec. 4.1 (pricing exceptions, discounts above limits, new commitments, payments and journal adjustments always need a human) and the Automation Matrix, which is stored as data and editable in super admin;
  - routes results below the confidence threshold to a named person, with context attached;
  - cites source records in answers;
  - writes everything to the audit trail.

  The provider key comes from env (Bloom dev key now; the JB Elite account later, per AI-10).
- **Model provider (P2).** `ai/provider.py` picks the Claude adapter (`AI_PROVIDER=claude` plus an Anthropic credential; `claude-opus-5-5` drafts and runs agent turns, `claude-haiku-5-5` sorts email) or a deterministic keyword mock (`ai/mock_rules.py`) used by tests, CI, seeds and demos. All calls go through `ai/llm.py`, which logs usage per task (`ai_usage`, the super admin "AI usage" tab, AI-10), records failures (`ai_failures`) and alerts after 3 in 15 minutes. Outside text is wrapped as `<untrusted_content>` and screened for hidden instructions (`ai/safety.py`, TMS-12). Reviews resolved in the AI queue call back into the owning module through `gateway.on_resolved(action)`.
- **AI comms (P2).** `modules/comms`: the `email_poll` job (and the mock inbound endpoint) store each message once by external id, match the sender (contact, supplier, staff, unknown), categorize it, and either route it (`comms_routing` rule, task to the account owner or least-loaded person) or send it to a named person. Category automation then runs: an RFQ becomes a draft quotation through the shared `quotations.create_draft` (stock reserved); a supplier email moves a PO date through `purchasing.apply_supplier_update`; a reply is drafted. A person always sends replies, and sensitive ones need a manager first.
- **Teams support agent (P2).** `modules/support`: Graph webhook, then a `support_events` queue (idempotent, retried by the `support_retry` job), then a verified client (Teams id linked to a contact), then context limited to that client, then one tool call, then the `support_matrix` mode (auto, confirm, staff approval or refuse), then a reply built from the re-read result. Staff takeover pauses the AI per conversation. `support_sla` records first-reply and resolution times per request against 180 s. Details and the live-tenant plan are in [feasibility-report](feasibility-report.md).
- **Field sales (P3).** `modules/field`: a visit is planned, then checked in with an arrival photo and the device's GPS position (distance to the customer's map pin, flagged outside `visit_checkin_radius_m`; an unpinned customer gets its pin from the first check-in). A recording (customer consent required) goes through `ai/transcribe.py` (`TRANSCRIBE_PROVIDER`, mock until a speech provider is chosen) and the transcript plus typed notes become AI-drafted minutes with next-best actions (`llm.structured("visit_minutes")`, AI-01). Nothing is created until the rep confirms: then opportunities (`pipeline.new_opportunity`, source `visit`), tasks (rep and logistics, in the shared `tasks` list) and `forecast_signals` (read by P7 forecasting). When a customer PO is recorded, `matching.classify` marks the sales order `deal.type` worked (visit, forecast or visit opportunity within `visit_match_window_days`) or windfall (sales managers notified); the nightly `deal_matching` job re-runs it and manager corrections are kept. `/field/map` aggregates revenue (PHP at BSP rate), visits, penetration and missed-opportunity flags (`missed_opportunity_rules`) per customer and territory; `/field/targets` gives target vs actual, weighted pipeline and commission forecast (`sales_targets`, `commission_plan`). Map tiles: Leaflet with OpenStreetMap by default, swappable with `REACT_APP_MAP_TILES_URL`.
- **Finance (P4).** `modules/finance`: `ledger.post` is the only writer of `journal_entries`. Each entry is one document holding all its lines (so it is atomic without multi-document transactions), balanced in the company's own currency, keyed by an idempotency key on its source document, and never edited (a reversal is a new entry; the original only gets its `reversed_by` link). Closed periods reject manual postings; automatic ones move to the next open month. Source modules call `finance/hooks.py` (sales order created or delivered, LOG-07 payment, goods receipt, supplier invoice matched); a failed hook never blocks the source document and the nightly `finance_sync` job retries idempotently. Customer invoices follow `billing_milestones` (draft on the trigger, posted when finance issues them; cost of sales posts with the delivery invoice); receipts post realised FX against the invoice's booked rate. Supplier invoices become payables once matched (Dr GRNI, Cr AP; GRNI carries price and FX differences until reviewed); paying one goes through the `payment` approval chain (AI-07) before it can be marked paid or matched on a bank line. Manual journals go through the `journal` chain. Bank statements (CSV, Excel, OFX) load into `bank_lines` and match receipts, invoices or approved payments. Statements, budgets, segments and consolidation aggregate the ledger: consolidated P&L at average BSP rates, balance sheet at closing rates, the translation reserve as the balancing figure, intercompany accounts eliminated. AI-05 computes its flags from the books and only asks the model to write the summary. Chart of accounts, tax rates and rules are placeholders until inputs 2 and 3. `backend/scripts/reset_finance.py` wipes finance data so the P4 seed runs again.
- **Expenses, HR and KPI (P5).** Three modules that reach the books only through `finance/hooks.py` and reach payroll only through the payroll inputs queue (`modules/hr/inputs.py`: one row per amount to pay or deduct, unique per source document; payroll runs consume pending rows up to their period and report `in_run`/`paid` back through `@inputs.on_status`). `modules/expenses`: one claim per receipt, OCR and AI validation through the gateway, budget check per person, department and company, approval chain from the authority matrix plus finance when the AI is unsure or over budget and the CEO (President) last; approved claims post Dr expense / Cr reimbursements payable (or the advance / petty cash fund) and queue a reimbursement; cash advances and petty cash funds with a liquidation sweep (cutoff, block, payroll deduction). `modules/hr`: employees and org, attendance, leave and overtime with approvals, payroll runs per company and cycle with placeholder statutory tables per country (`statutory.py`, pure functions), payslips, skills matrix (for P6 dispatch), recruitment and onboarding, assets and admin requests, self-service under `/api/hr/me` (signed-in user only, own record), parallel-run comparison for INT-06. `modules/kpi`: dashboards, targets, funnel (revenue from issued invoices, gross profit from COGS journal lines), commission runs from `commission_plan` + `commission_policy` with worked vs windfall treatment and one lock per sales order (`commission_deals`), performance and incentive report, `/api/kpi/me`. Approval doc types added: cash_advance, leave, overtime, payroll, commission, admin_request; `approvals.request` takes `extra_roles` and skips the requester's own tier by default (`skip_own_role`, CEO when nothing is left), and `approvals.decide` is atomic per step (a concurrent second decision gets 409, so decision hooks run once). The free-standing `POST /api/approvals` refuses a `doc_id` for doc types that have a decision handler. Concurrency rules in P5: every state change that moves money is one conditional update (claim submit and finalise, advance release, cash returns against the outstanding balance, payroll paid/cancel, input claims); payroll coverage is a `payroll_coverage` row per company, period, cycle and employee (unique `_id`), so one employee is in one live run per cycle; one draft commission run per company and month (unique partial index). Receipts dated in the future, before 2000 or older than a hard limit are refused; claim categories must be in the policy's accepted list. KPI "earned" commission counts approved, in-payroll and paid runs only; drafts and submitted runs show as awaiting approval. Payroll periods are bounded to 2000-01 .. 12 months ahead. `backend/scripts/reset_p5.py` wipes P5 data so the P5 seed runs again.
- **Integrations.** Each external system sits behind an interface with a mock and a real adapter. Real adapters are tested against Bloom-owned sandboxes (M365 developer tenant, Meta WhatsApp test number, Maps key) before client credentials exist.
- **Rules.** Every Rulebook-driven value lives in the rules engine. Until the client confirms them, values are seeded as flagged placeholders.
- **Feature flags.** Each module tab can be hidden per environment, so client demos show only finished work.

## Data

- Synthetic dataset: semiconductor test equipment distributor with PH/TH/SG/US entities, test handlers + spare parts, suppliers, and about 2 years of quotes, POs, tickets and visits.
- Client data arrives through `templates/import/` + `app/importers` (see [CLIENT-BLOCKERS](CLIENT-BLOCKERS.md)).
