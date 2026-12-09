# Decision log

Decisions that shaped JB Elite One, oldest first. Dates come from the git history (the first commit of the code or doc named in Source) because the repo has no dated decision records. Status Default (unconfirmed) means the choice is a placeholder awaiting JB Elite sign-off (see [client blockers](client-blockers.md)). Status Superseded means a later decision replaced it.

## Summary

| ID | Date | Title | Area | Status |
| --- | --- | --- | --- | --- |
| D-001 | 2026-11-10 | Start as a CEO dashboard POC on FastAPI, MongoDB and React | Architecture | Accepted |
| D-002 | 2026-11-25 | Build in vertical phases P0 to P10, each demoable | Delivery | Accepted |
| D-003 | 2026-11-25 | Never block on missing client info | Delivery | Accepted |
| D-004 | 2026-11-25 | Emergent-compatible deploy shape | Deploy | Accepted |
| D-005 | 2026-11-25 | Mobile and website sit beside backend and frontend | Deploy | Accepted |
| D-006 | 2026-11-28 | Core never imports modules | Architecture | Accepted |
| D-007 | 2026-11-28 | Share code through service files, not routers | Architecture | Accepted |
| D-008 | 2026-11-28 | Role-based access by module and action, scoped by company and country | Security | Accepted |
| D-009 | 2026-11-28 | Password plus TOTP MFA, required for money roles | Security | Accepted |
| D-010 | 2026-11-28 | Lock an email for 15 minutes after 5 failed sign-ins | Security | Accepted |
| D-011 | 2026-11-28 | Audit every write and every sign-in | Security | Accepted |
| D-012 | 2026-11-28 | Business rules live in a versioned rules engine | Rules | Accepted |
| D-013 | 2026-11-28 | Seeded rule values are placeholders awaiting the rulebook | Rules | Default (unconfirmed) |
| D-014 | 2026-11-28 | Money in integer minor units with a currency code | Finance | Accepted |
| D-015 | 2026-11-28 | Exchange rates from the BSP daily reference rate | Finance | Default (unconfirmed) |
| D-016 | 2026-11-28 | Jobs run in-process with a Mongo leader lock | Architecture | Accepted |
| D-017 | 2026-11-28 | AI gateway with an always-human list and confidence routing | AI | Accepted |
| D-018 | 2026-11-28 | Stock changes only through one module with atomic reservations | Inventory | Accepted |
| D-019 | 2026-11-28 | Quotations reserve stock on save for 14 days | Inventory | Default (unconfirmed) |
| D-020 | 2026-11-28 | Files live in MongoDB GridFS | Architecture | Accepted |
| D-021 | 2026-11-28 | CEO role gets an explicit module list instead of a wildcard | Security | Superseded |
| D-022 | 2026-11-28 | POC demo dashboard with keyword question bar | Product | Superseded |
| D-023 | 2026-11-29 | AI is a deterministic keyword mock unless a provider key is set | AI | Accepted |
| D-024 | 2026-11-29 | All model calls go through one wrapper that logs usage and failures | AI | Accepted |
| D-025 | 2026-11-29 | Journal entries are immutable, balanced and written only by one function | Finance | Accepted |
| D-026 | 2026-11-29 | Other modules post to the books only through finance hooks | Finance | Accepted |
| D-027 | 2026-11-29 | Money-moving state changes are single conditional updates | Architecture | Accepted |
| D-028 | 2026-11-29 | Approvals skip the requester and decide atomically | Rules | Default (unconfirmed) |
| D-029 | 2026-11-29 | Expenses and KPI reach payroll only through a queue | HR | Accepted |
| D-030 | 2026-11-29 | Payroll statutory tables are placeholders per country | HR | Default (unconfirmed) |
| D-031 | 2026-11-29 | The Teams agent acts by matrix and a person sends emails | AI | Accepted |
| D-032 | 2026-11-29 | Visit check-in outside the radius is allowed but flagged | Product | Default (unconfirmed) |
| D-033 | 2026-11-30 | Service tickets reuse the existing tickets collection | Architecture | Accepted |
| D-034 | 2026-11-30 | Dispatch ranks by skill, distance and load | Service | Default (unconfirmed) |
| D-035 | 2026-12-04 | Every AI answer cites real records | AI | Accepted |
| D-036 | 2026-12-04 | Forecast is computed live and switches to a history model later | Intelligence | Default (unconfirmed) |
| D-037 | 2026-12-04 | Portal tokens are separate from staff tokens | Security | Accepted |
| D-038 | 2026-12-04 | Portal access by approved email domain | Product | Accepted |
| D-039 | 2026-12-04 | Portal sections follow a visibility rule | Product | Default (unconfirmed) |
| D-040 | 2026-12-04 | Bloom events arrive on a signed webhook of our own design | Integration | Default (unconfirmed) |
| D-041 | 2026-12-05 | Redact ids, bank numbers, cards and secrets before any provider call | Security | Accepted |
| D-042 | 2026-12-05 | AI billed on JB Elite's own Anthropic account | AI | Default (unconfirmed) |
| D-043 | 2026-12-05 | Public inquiry endpoint is anonymous but capped | Security | Accepted |
| D-044 | 2026-12-05 | Mobile writes go through an outbox with idempotency keys | Mobile | Accepted |
| D-045 | 2026-12-05 | Location sharing is consent based and only while clocked in | Product | Default (unconfirmed) |
| D-046 | 2026-12-05 | Staff guides live in the backend | Docs | Accepted |
| D-047 | 2026-12-05 | Refuse to start with weak secrets outside demo mode | Security | Accepted |
| D-048 | 2026-12-05 | Encrypt the most sensitive fields in the app | Security | Accepted |
| D-049 | 2026-12-05 | Daily backups, monthly restore drills | Operations | Accepted |
| D-050 | 2026-12-05 | Go-live on Dec 21 with a parallel run to Full Transition | Delivery | Accepted |

### D-001 Start as a CEO dashboard POC on FastAPI, MongoDB and React
- Date: 2026-11-10
- Area: Architecture
- Status: Accepted
- Context: The project began as a demo of a CEO dashboard on synthetic data.
- Decision: Backend is FastAPI with Motor and MongoDB; frontend is React (CRA with craco) and Tailwind, with yarn.
- Consequences: Every later module reuses this stack, which matches what Emergent can run.
- Source: CLAUDE.md; commits 497c69b, 011f9a0

### D-002 Build in vertical phases P0 to P10, each demoable
- Date: 2026-11-25
- Area: Delivery
- Status: Accepted
- Context: The scope of work has about 190 Annex B-1 feature IDs and a fixed go-live.
- Decision: Phases are vertical business-flow slices. Each ends demoable on staging, and each feature ID sits in exactly one phase.
- Consequences: Progress is a tick list per phase; the status is easy to report to the client.
- Source: docs/plan/README.md (commit befd0ad)

### D-003 Never block on missing client info
- Date: 2026-11-25
- Area: Delivery
- Status: Accepted
- Context: Client inputs were due Nov 24 and are still pending.
- Decision: Assume a sensible default or a PLACEHOLDER (rule flag or mock adapter), log it in the client blockers file, keep building and collect inputs later in one batch.
- Consequences: Work continues, but every assumption must be confirmed before go-live.
- Source: CLAUDE.md; docs/CLIENT-BLOCKERS.md

### D-004 Emergent-compatible deploy shape
- Date: 2026-11-25
- Area: Deploy
- Status: Accepted
- Context: Emergent runs only two processes against managed MongoDB.
- Decision: Keep `backend/` (uvicorn `server:app` on :8001, routes under `/api`) and `frontend/` (CRA and yarn on :3000) deployable as is.
- Consequences: No separate worker processes, no outside storage, and no extra servers.
- Source: docs/architecture.md

### D-005 Mobile and website sit beside backend and frontend
- Date: 2026-11-25
- Area: Deploy
- Status: Accepted
- Context: Emergent ignores any folder other than `backend/` and `frontend/`.
- Decision: `mobile/` (Expo, shipped by EAS) and `website/` (Next.js static export, staged on a Vercel preview with root dir `website`) are separate deliverables in the same repo.
- Consequences: Each has its own run and deploy path; the website domain waits on WEB-04.
- Source: docs/architecture.md; docs/runbook.md section 1

### D-006 Core never imports modules
- Date: 2026-11-28
- Area: Architecture
- Status: Accepted
- Context: The server started as one file and was split into an app package.
- Decision: `app/core` never imports `app/modules`. Module indexes register through `core/db.register_indexes` in `modules/indexes.py`. A new module adds a router, `require(module, action)` on routes, `audit.log` on writes and `export.register` for lists.
- Consequences: Modules stay independent and the core is reusable.
- Source: CLAUDE.md; commit f9f5bfe

### D-007 Share code through service files, not routers
- Date: 2026-11-28
- Area: Architecture
- Status: Accepted
- Context: Modules need each other's logic (for example customers, tickets, orders).
- Decision: Never import another module's router. Shared pieces live in the owning module's service file (for example `sales/customers.insert_customer`, `service/tickets.open_from_channel`, `purchasing/service.apply_supplier_update`). Shared helpers live in `app/modules/common.py`.
- Consequences: Cross-module calls go through a small, named surface.
- Source: CLAUDE.md

### D-008 Role-based access by module and action, scoped by company and country
- Date: 2026-11-28
- Area: Security
- Status: Accepted
- Context: Staff work across PH, TH, SG and US entities and many departments.
- Decision: Roles grant view, create, edit, approve, delete or export per module (LEAD, WORK and VIEW levels). Every route uses `require(module, action)`; list queries pass a company and country scope filter.
- Consequences: The sidebar shows only permitted tabs. A route inventory test fails on any route without an auth dependency.
- Source: backend/app/core/rbac.py; backend/app/seed/roles.py; docs/security.md (commit 6d0f4e9)

### D-009 Password plus TOTP MFA, required for money roles
- Date: 2026-11-28
- Area: Security
- Status: Accepted
- Context: Roles that move money or see payroll need a second factor.
- Decision: bcrypt passwords, HS256 JWT bearer sessions and TOTP codes (one window of drift allowed). Roles flagged `mfa_required` (super_admin, ceo, finance_manager by default) must enrol when `MFA_ENFORCE=true`. MFA secrets are stored encrypted.
- Consequences: `MFA_ENFORCE` must be true on staging and production. It is off in local dev.
- Source: backend/app/modules/auth/router.py; backend/app/seed/roles.py (commit badddc8)

### D-010 Lock an email for 15 minutes after 5 failed sign-ins
- Date: 2026-11-28
- Area: Security
- Status: Accepted
- Context: Brute-force protection must not reveal which accounts exist.
- Decision: Five failed attempts in 15 minutes lock the email, known or unknown. The right password is refused while locked.
- Consequences: An attacker can lock a known account for 15 minutes. This is a known trade-off; watch `auth.login_failed` in the audit log.
- Source: backend/app/core/auth.py; docs/security.md

### D-011 Audit every write and every sign-in
- Date: 2026-11-28
- Area: Security
- Status: Accepted
- Context: Finance and HR need a record of who did what and why.
- Decision: `audit.log` is called on every write and on auth events, with actor, before and after values and a reason where given.
- Consequences: Rule changes and approvals are traceable. Audit writes are expected in every new module.
- Source: backend/app/core/audit.py; docs/architecture.md (commit 850f390)

### D-012 Business rules live in a versioned rules engine
- Date: 2026-11-28
- Area: Rules
- Status: Accepted
- Context: Many values (limits, SLAs, payroll tables) are not yet known and will change.
- Decision: Every rulebook value is a rule with versions and a reason for change, editable in Super Admin. Values not yet confirmed are seeded flagged PLACEHOLDER.
- Consequences: Go-live check: no amber PLACEHOLDER dots left in the rules list.
- Source: backend/app/rules; docs/admin-guide.md (commit c5825b4)

### D-013 Seeded rule values are placeholders awaiting the rulebook
- Date: 2026-11-28
- Area: Rules
- Status: Default (unconfirmed)
- Context: The client rulebook (input 3) has not arrived.
- Decision: About seventy rules (authority matrix, expense policy, commission plan, SLA, portal visibility and more) hold Bloom's assumed values.
- Consequences: Each must be confirmed with JB Elite and saved as confirmed. See client blockers.
- Source: docs/CLIENT-BLOCKERS.md input 3

### D-014 Money in integer minor units with a currency code
- Date: 2026-11-28
- Area: Finance
- Status: Accepted
- Context: Floating point rounding is not acceptable in books.
- Decision: Amounts are stored as integer minor units plus currency. Conversion goes through `core/fx` using BSP daily rates, and each converted figure records its rate date.
- Consequences: All new money fields follow this; display formatting happens at the edge.
- Source: CLAUDE.md; docs/architecture.md (commit 270e5ab)

### D-015 Exchange rates from the BSP daily reference rate
- Date: 2026-11-28
- Area: Finance
- Status: Default (unconfirmed)
- Context: Multi-currency (PLT-05) needs a rate source; the live BSP endpoint is not confirmed.
- Decision: A job fetches and stores rates with history. Today it runs on a mock rate source.
- Consequences: PLT-05 stays open until the live endpoint (`integrations/fx/bsp.py`) is confirmed.
- Source: docs/plan/phase-00-foundation.md

### D-016 Jobs run in-process with a Mongo leader lock
- Date: 2026-11-28
- Area: Architecture
- Status: Accepted
- Context: Emergent has no separate worker processes.
- Decision: APScheduler runs inside the API process. A Mongo leader lock stops duplicate runs if Emergent scales out.
- Consequences: `JOBS_ENABLED` must stay true. Jobs are listed in Super Admin under Jobs.
- Source: docs/architecture.md (commit 270e5ab)

### D-017 AI gateway with an always-human list and confidence routing
- Date: 2026-11-28
- Area: AI
- Status: Accepted
- Context: Schedule B section 4.1 says prices, discounts, new commitments, payments and journals always need a person.
- Decision: Every AI action goes through `ai/gateway.decide`. Always-human actions cannot be switched to automatic. The automation matrix is data, editable in Super Admin. Results below the confidence threshold go to a named person.
- Consequences: Reviews appear in AI Assistant, and urgent ones notify the reviewer.
- Source: backend/app/ai/gateway.py (commit f27eb13)

### D-018 Stock changes only through one module with atomic reservations
- Date: 2026-11-28
- Area: Inventory
- Status: Accepted
- Context: Two reps must never promise the same units.
- Decision: All stock changes go through `modules/inventory/stock.py`. A reservation is one conditional update per location, so concurrent quotes cannot over-reserve.
- Consequences: Availability is on hand minus reserved. Goods receipts re-reserve for waiting orders, oldest first.
- Source: docs/architecture.md; backend/app/modules/inventory/stock.py

### D-019 Quotations reserve stock on save for 14 days
- Date: 2026-11-28
- Area: Inventory
- Status: Default (unconfirmed)
- Context: Quotes need a hold, but it must expire.
- Decision: Saving a quotation reserves free stock for `reservation_hold_days` (14). On a customer PO the reservation moves to the sales order and stops expiring.
- Consequences: The hold length is a PLACEHOLDER to confirm.
- Source: backend/app/seed/rules.py; docs/plan/phase-01-rfq-to-delivery.md

### D-020 Files live in MongoDB GridFS
- Date: 2026-11-28
- Area: Architecture
- Status: Accepted
- Context: Emergent offers no outside file storage.
- Decision: Proof of delivery, receipts, recordings and documents go through `app/core/files.py` into GridFS. Downloads check module access and company scope.
- Consequences: Backups include files. Uploads are type checked and capped at 15 MB (50 MB for audio).
- Source: docs/architecture.md; docs/security.md (commit 0efbb7d)

### D-021 CEO role gets an explicit module list instead of a wildcard
- Date: 2026-11-28
- Area: Security
- Status: Superseded
- Context: The first CEO role used the all-modules wildcard, which also covered Super Admin.
- Decision: Replaced by an explicit list of business modules (view, approve, export) with no `admin`, applied to stored roles by migration.
- Consequences: Superseded the wildcard CEO grant; the CEO reads Super Admin only if given it separately (the admin guide says the CEO can view it read-only, unconfirmed).
- Source: backend/app/seed/roles.py (`_ceo_without_admin`, PLT-02)

### D-022 POC demo dashboard with keyword question bar
- Date: 2026-11-28
- Area: Product
- Status: Superseded
- Context: The POC dashboard showed synthetic numbers and answered with keywords.
- Decision: Replaced by the live CEO dashboard v1, then by the full CEO view in P7 with filters, digest and cited Ask the AI. The v1 keyword answer remains only as a fallback.
- Consequences: The POC code path is no longer the main CEO view.
- Source: commits ba649f3, a4e6fd4; docs/architecture.md

### D-023 AI is a deterministic keyword mock unless a provider key is set
- Date: 2026-11-29
- Area: AI
- Status: Accepted
- Context: Tests, seeds and demos must be repeatable and must not send data out.
- Decision: `AI_PROVIDER=mock` is the default. `AI_PROVIDER=claude` with a key switches to the Claude adapter. Seeds always run on the mock, and tests assume the mock.
- Consequences: Mock answers are keyword based and not representative of real AI quality.
- Source: docs/architecture.md; CLAUDE.md (commit 6fbc638)

### D-024 All model calls go through one wrapper that logs usage and failures
- Date: 2026-11-29
- Area: AI
- Status: Accepted
- Context: Billing (AI-10) and reliability need a single place.
- Decision: Model calls only through `app/ai/llm.py`. Each call writes `ai_usage`; failures go to `ai_failures` and alert after 3 in 15 minutes. Reviews resolve back to modules through `@gateway.on_resolved(action)`.
- Consequences: Super Admin shows usage per task and model.
- Source: docs/architecture.md; docs/ai-data-protection.md

### D-025 Journal entries are immutable, balanced and written only by one function
- Date: 2026-11-29
- Area: Finance
- Status: Accepted
- Context: The books must be auditable.
- Decision: `finance/ledger.post` is the only writer of `journal_entries`. Each entry holds all its lines, balances in the company's currency, carries an idempotency key and is never edited. Corrections are reversals. Closed periods reject manual postings.
- Consequences: A nightly trial-balance check alerts on drift.
- Source: docs/architecture.md; CLAUDE.md (commit 70ec196)

### D-026 Other modules post to the books only through finance hooks
- Date: 2026-11-29
- Area: Finance
- Status: Accepted
- Context: Sales, logistics and purchasing events must reach the ledger without coupling.
- Decision: Modules call `finance/hooks.py` and read the books only through `finance/queries.py`. A failed hook never blocks the source document; the nightly `finance_sync` job retries idempotently.
- Consequences: Customer payments use `hooks.record_customer_payment`.
- Source: CLAUDE.md; docs/architecture.md

### D-027 Money-moving state changes are single conditional updates
- Date: 2026-11-29
- Area: Architecture
- Status: Accepted
- Context: QA proved races in claim submit, advance release, payroll and similar flows.
- Decision: Every state change that moves money is one conditional update. Payroll coverage uses unique rows per company, period, cycle and employee; one draft commission run per company and month.
- Consequences: Concurrency tests use the shared `run` fixture, never a new event loop.
- Source: CLAUDE.md; docs/architecture.md (P5)

### D-028 Approvals skip the requester and decide atomically
- Date: 2026-11-29
- Area: Rules
- Status: Default (unconfirmed)
- Context: Nobody may approve their own request, and double decisions must not run hooks twice.
- Decision: `approvals.request` skips the requester's own tier by default. `approvals.decide` is atomic per step (a second decision gets 409). A reminder goes out after 24 hours and escalation to the CEO after 48 hours.
- Consequences: Chains, amounts and timings are placeholders until the rulebook arrives.
- Source: backend/app/core/approvals.py; backend/app/rules/authority.py

### D-029 Expenses and KPI reach payroll only through a queue
- Date: 2026-11-29
- Area: HR
- Status: Accepted
- Context: Payroll needs one row per amount to pay or deduct, with no double counting.
- Decision: `hr/inputs.py` holds the payroll inputs queue, unique per source document. Payroll runs consume pending rows and report back through `@inputs.on_status`.
- Consequences: Reimbursements are paid with the next payroll after the last approval.
- Source: docs/architecture.md (P5)

### D-030 Payroll statutory tables are placeholders per country
- Date: 2026-11-29
- Area: HR
- Status: Default (unconfirmed)
- Context: Statutory rates were not provided (Schedule B section 7.2).
- Decision: PH semi-monthly with SSS, PhilHealth, Pag-IBIG and BIR TRAIN tables, TH social security and PIT, SG CPF and a US flat placeholder, as pure functions in `statutory.py`.
- Consequences: Payroll runs in parallel against the current tool until figures match.
- Source: docs/CLIENT-BLOCKERS.md; backend/app/modules/hr

### D-031 The Teams agent acts by matrix and a person sends emails
- Date: 2026-11-29
- Area: AI
- Status: Accepted
- Context: The agent must not make commercial commitments.
- Decision: A verified client, context limited to that client, one tool call, then the `support_matrix` mode (auto, confirm, staff approval or refuse). Cancelling is always refused. Staff can take over a chat. Email replies are always sent by a person; sensitive ones need a manager first.
- Consequences: Reply route in Teams (TMS-07) still needs written agreement after the feasibility test.
- Source: docs/architecture.md; docs/feasibility-report.md

### D-032 Visit check-in outside the radius is allowed but flagged
- Date: 2026-11-29
- Area: Product
- Status: Default (unconfirmed)
- Context: Reps sometimes check in away from the pin, and a hard block would stop work.
- Decision: Check-in needs a photo and GPS. Outside `visit_checkin_radius_m` (500 m, plus a capped accuracy allowance) it is saved and flagged for the manager. An unpinned customer gets its pin from the first check-in.
- Consequences: Radius is a PLACEHOLDER; low-accuracy fixes cannot widen it by more than 100 m.
- Source: backend/app/modules/field/visits.py

### D-033 Service tickets reuse the existing tickets collection
- Date: 2026-11-30
- Area: Architecture
- Status: Accepted
- Context: KPI-06 already reads engineer response and resolution fields.
- Decision: Service tickets, Teams tickets and portal tickets are the same `tickets` documents with the same field names. Engineers see only their own tickets and work orders.
- Consequences: SLA clocks and AI triage apply to every channel.
- Source: docs/architecture.md (P6); commit b8d29da

### D-034 Dispatch ranks by skill, distance and load
- Date: 2026-11-30
- Area: Service
- Status: Default (unconfirmed)
- Context: Managers need a fair, explainable pick.
- Decision: Weights skill 45, distance 30, load 25; at most 5 open jobs. Picking someone other than the top available engineer needs an audited reason.
- Consequences: Weights and the model-to-skill map are placeholders.
- Source: backend/app/modules/service/dispatch.py; docs/CLIENT-BLOCKERS.md

### D-035 Every AI answer cites real records
- Date: 2026-12-04
- Area: AI
- Status: Accepted
- Context: CEO and staff answers must be checkable.
- Decision: Answers, briefs and diagnoses return `sources: [{type, id, label, link}]`. The CEO advisor tags each fact `[type:id]` and returns only sources present in the facts block. A brief citing anything outside its facts goes to review.
- Consequences: Citations link to real pages; there is no opportunity detail page yet.
- Source: docs/architecture.md (P7); commit a4e6fd4

### D-036 Forecast is computed live and switches to a history model later
- Date: 2026-12-04
- Area: Intelligence
- Status: Default (unconfirmed)
- Context: New deals and visit signals must move the forecast without a refresh.
- Decision: Actual plus open pipeline at stage probability plus visit signals, with scenarios. After 60 closed deals the method switches to a history model.
- Consequences: Probabilities (10, 30, 60 percent) and the switch point are placeholders.
- Source: backend/app/modules/intel/forecast.py (commit 5de2b72)

### D-037 Portal tokens are separate from staff tokens
- Date: 2026-12-04
- Area: Security
- Status: Accepted
- Context: Customers must never reach staff routes, or the reverse.
- Decision: Customer users have `kind: customer`, a `customer_code` and a `portal_role`. Portal JWTs carry `typ: portal` and only `portal_user` accepts them. The user's email domain is re-checked on every request. Every portal query filters by customer.
- Consequences: Another customer's ids answer 404.
- Source: docs/security.md; backend/app/modules/auth/deps.py (commit a78d4f9)

### D-038 Portal access by approved email domain
- Date: 2026-12-04
- Area: Product
- Status: Accepted
- Context: JB Elite needs controlled self-service for customer staff.
- Decision: Staff approve domains on the customer page. A person at that domain requests access, staff or the customer's portal admin approve with a role, and a single-use hashed invite sets the password. Free-mail domains can never be approved. Removing a domain revokes access at once.
- Consequences: The access request page answers the same for any domain.
- Source: docs/architecture.md (P8a); backend/app/core/email_domains.py

### D-039 Portal sections follow a visibility rule
- Date: 2026-12-04
- Area: Product
- Status: Default (unconfirmed)
- Context: Which customer role sees what is not yet confirmed.
- Decision: Default: purchasing sees orders and quotes, management adds users, engineers see orders, machines and tickets, portal admin sees orders and users. Prices show only with Quotes and RFQs.
- Consequences: Rule `portal_visibility` needs JB Elite's confirmation.
- Source: docs/CLIENT-BLOCKERS.md; guides/customer-portal.md

### D-040 Bloom events arrive on a signed webhook of our own design
- Date: 2026-12-04
- Area: Integration
- Status: Default (unconfirmed)
- Context: The real BloomEngage and BloomConnect payloads are not yet agreed.
- Decision: HMAC-SHA256 signature in `X-Bloom-Signature`, a unix timestamp within 5 minutes and a unique event id. Leads match a customer by contact email, approved domain or phone, else wait in Marketing, Leads.
- Consequences: Webhook contract and secret must be agreed with the Bloom products before `BLOOM_MODE=live`.
- Source: docs/CLIENT-BLOCKERS.md; backend/app/modules/marketing/sync.py (commit ca456be)

### D-041 Redact ids, bank numbers, cards and secrets before any provider call
- Date: 2026-12-05
- Area: Security
- Status: Accepted
- Context: AI-11 requires protecting JB Elite data sent to a provider.
- Decision: `llm.py` masks labelled government ids, PH id shapes, bank accounts, Luhn-valid card numbers and secrets in every prompt. Switch off only by the `ai_redaction` rule, for troubleshooting.
- Consequences: Receipt images and PDFs are sent as is, and names, addresses and emails are not masked.
- Source: docs/ai-data-protection.md (commit d564881)

### D-042 AI billed on JB Elite's own Anthropic account
- Date: 2026-12-05
- Area: AI
- Status: Default (unconfirmed)
- Context: AI-10 says usage runs on the client's own provider account; Bloom does not resell.
- Decision: JB Elite creates the account and key. Bloom sets `ANTHROPIC_API_KEY`. Commercial Terms apply; whether to request zero data retention is open.
- Consequences: Real AI answers and AI-10 wait on input 7.
- Source: docs/ai-data-protection.md; docs/CLIENT-BLOCKERS.md

### D-043 Public inquiry endpoint is anonymous but capped
- Date: 2026-12-05
- Area: Security
- Status: Accepted
- Context: The website form must feed the CRM without being a spam channel.
- Decision: `POST /api/public/inquiry` returns the same 202 for any accepted body, drops honeypot hits, and caps 10 per IP and 5 per email per hour (keyed on the right-most `X-Forwarded-For`). Only an exact contact email attaches to a customer; a domain or phone match waits for staff.
- Consequences: Confirm how many proxies sit before the API on the final host.
- Source: docs/CLIENT-BLOCKERS.md; backend/app/modules/public/router.py (commit 45ecc46)

### D-044 Mobile writes go through an outbox with idempotency keys
- Date: 2026-12-05
- Area: Mobile
- Status: Accepted
- Context: Field staff work offline and connections drop mid-send.
- Decision: The app saves every write on the phone and sends in order with an `Idempotency-Key`. The API middleware stores the first answer per user and key for 7 days, so retries never apply twice. Never remove the middleware.
- Consequences: Refused writes stay on the phone as needs attention until fixed or removed.
- Source: backend/app/core/idempotency.py; docs/architecture.md (commit e30281c)

### D-045 Location sharing is consent based and only while clocked in
- Date: 2026-12-05
- Area: Product
- Status: Default (unconfirmed)
- Context: Background GPS raises privacy and app-store questions.
- Decision: Field roles only, after a versioned consent, only between clock-in and clock-out plus a short grace, one point a minute, kept 30 days, newest point shown on the dispatch map.
- Consequences: Who sees positions, retention and the consent wording need JB Elite approval.
- Source: backend/app/modules/location/router.py; docs/CLIENT-BLOCKERS.md

### D-046 Staff guides live in the backend
- Date: 2026-12-05
- Area: Docs
- Status: Accepted
- Context: Emergent deploys only `backend/` and `frontend/`.
- Decision: The 18 guides are markdown in `backend/app/modules/help/guides/` (screenshots in `img/`), loaded at startup, so restart after editing. The Help center searches them and Ask how to answers with citations.
- Consequences: `docs/user-guide/README.md` is only an index.
- Source: docs/user-guide/README.md (commit d32b281)

### D-047 Refuse to start with weak secrets outside demo mode
- Date: 2026-12-05
- Area: Security
- Status: Accepted
- Context: A production host once could have started on the development secrets.
- Decision: With `DEMO_LOGIN` off, startup fails for an empty, default or short `JWT_SECRET` and for unset, short or default Teams and Bloom webhook secrets in every mode. The webhooks also refuse the dev secrets.
- Consequences: Staging needs real secrets before it can start with demo login off.
- Source: backend/app/core/startup_checks.py; docs/security.md (commit 7366da0)

### D-048 Encrypt the most sensitive fields in the app
- Date: 2026-12-05
- Area: Security
- Status: Accepted
- Context: Database access alone must not expose MFA secrets, government ids or bank details.
- Decision: Fernet encryption on `mfa_secret_enc`, `gov_ids_enc` and `bank_enc`. The key is `FIELD_ENCRYPTION_KEY`, kept in Bloom's password vault apart from backups. Values show masked by default.
- Consequences: A restore without the same key loses those fields.
- Source: docs/security.md; backend/app/core/security.py

### D-049 Daily backups, monthly restore drills
- Date: 2026-12-05
- Area: Operations
- Status: Accepted
- Context: PLT-08 requires verified backups.
- Decision: `backup.sh` writes a timestamped gzip archive (14 days kept, plus a weekly off-host copy for 12 weeks). `restore.sh` refuses the live database without `--force`. `verify_restore.py` compares counts. The 2026-12-05 drill backed up and restored a 126-collection dev database.
- Consequences: Schedule on the host or use Atlas backups; drill monthly during the parallel run.
- Source: docs/security.md; docs/runbook.md section 5 (commit 5fd424f)

### D-050 Go-live on Dec 21 with a parallel run to Full Transition
- Date: 2026-12-05
- Area: Delivery
- Status: Accepted
- Context: JB Elite keeps its current systems as the record at first.
- Decision: Freeze feature merges from Dec 19. After go-live, weekly reconciliation per department until JB Elite confirms Full Transition in writing, no later than Jun 21, 2027.
- Consequences: Demo logins must be off and real users created before opening access.
- Source: docs/runbook.md sections 6 and 8

### D-051 React Bits components adapted in the app, with a Motion and effects setting

- Status: Accepted
- Context: The P21 review asked for richer motion and glass across the staff app without making it slower on older phones or harder to use with reduced motion.
- Decision: Port 17 React Bits components into `frontend/src/components/ui/motion/` (each keeps an "after React Bits' X" header, uses lucide icons, theme classes and the JB blue accent, and has native roles and a full keyboard path). React Bits is licensed MIT with the Commons Clause: we may use and adapt the components inside JB Elite One, but may not sell the components themselves as a product. Add one Motion and effects setting (Auto, Full, Light, Off) that every animation and the glass follow.
- Consequences: The `motion` library stays out of the main bundle; canvases load lazily and only at Full. Backgrounds are limited by the PLACEHOLDER rule `appearance_backgrounds` until the client says who should get them.
- Source: docs/plan/P21-role-first-screens.md (H1); docs/handbook/developer/frontend.md "Motion and effects"

