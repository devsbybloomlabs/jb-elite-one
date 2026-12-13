# P28 security audit (SEC4)

Date 2026-12-14. Scope: a whole-backend sweep with weight on the older modules (sales, inventory, purchasing,
logistics, finance, expenses, hr, kpi, service, field, intel, portal, marketing, public, itinerary, activity, search,
today, notifications, admin, imports, export, files, AI agent DENY list), plus frontend and mobile token storage.
P24, P25 and P27 fixes were not re-reported; nothing I looked at had regressed.
Method: code reading, a route inventory built from the FastAPI source (744 route decorators, 28 without a user
dependency, all on the known public list), a role-by-role sweep of every parameterless GET against the dev backend
(8 roles), a cross-company IDOR sweep of every `list -> /{id}` pair (PH-scoped users against SG/TH/US rows: no hit),
and an empty-body write sweep as the Staff and engineer roles (253 write routes: all 401/403/404/422 except the
intended `POST /comms/poll` for a comms creator). "Proved" means reproduced against the running backend. "Suspected"
means read from code, not reproduced.

Side effects on the dev DB (clean up if you care):
- User `usr_582ab7ddd1bf4e58` (`p28-probe@jbelite.demo`), left deactivated, role now `ceo`. Its role `p28_probe_admin`
  was deleted. Audit rows `user.created`, `user.updated`, `role.created`, `role.deleted` remain.
- Two inventory movements for SKU `3uytzt` (1 unit CEB-WH1 to BKK-WH1 by Carlo Mendoza, then 1 unit back by the admin).
  Net stock unchanged.

Ranking: SEC4-1 high; SEC4-2 to SEC4-6 medium; the rest low. Fix order suggestion: 1, 2, 3, 4, 5, 6, then the lows.

---

## SEC4-1 (high, proved) A delegated admin can make themselves (or anyone) CEO with every company, and can reset the CEO's password

- Where: `backend/app/modules/admin/users.py:71-97` (`_guard_grant`, `_guard_target`, `_guard_perms`), `users.py:131-152`
  (`update_user`), `users.py:154-165` (`reset_password`), `users.py:195-230` (roles).
- Wrong: the P24/P25 guards only know two things: the literal `super_admin` role, and a role whose permissions contain a
  top-level `*` or `admin: *`. The seeded `ceo` role is neither (it holds `["*"]` on every module except `admin`), so it is
  treated as an ordinary role. A user whose role holds only `admin: [view, edit]` (the shape of the P25 delegated test
  roles) can: PATCH any user, themselves included, to any role except `super_admin`; set `company_ids` to `["*"]`;
  reset the password and MFA of the CEO (not a "full access" target by the guard's definition) and sign in as them;
  and write a new role with every module and every action spelled out (the guard only blocks the `*` key).
  `uid == user["_id"]` is only checked for deactivation.
- Exploit (proved): created a role with `admin: [view, edit]` and a user holding it, signed in as that user, then
  `PATCH /api/admin/users/<own id> {"role_ids":["ceo"],"company_ids":["*"]}` returned 200. After a fresh login the same
  account read `/api/approvals/all` (373 items across companies) and `/api/finance/overview`, and could decide any
  approval whose step is `ceo`. Nothing in the product stops a person with Control Room edit from approving their own
  requests this way.
- Fix: define "privileged" once: a role is privileged when it holds `approve` on any module, `*`, or any `admin` action.
  Only a super admin may grant, remove, edit or reset someone holding a privileged role. Nobody may change their own
  `role_ids` or `company_ids`. A non-super admin may only assign roles whose permissions are a subset of their own and
  company scopes inside their own. Add a test that a user with only `admin edit` gets 403 on all of the above.

## SEC4-2 (medium, proved from code and rules list) Security-relevant rules that a delegated admin can edit (`SUPER_ONLY_RULES` is incomplete)

- Where: `backend/app/modules/admin/router.py:96-108` (`SUPER_ONLY_RULES`, `put_rule`, which only needs `admin edit`).
- Wrong: 91 rules exist; 19 are super-only. Rules that change who may approve what, or remove a control, are open to any
  holder of `admin edit`: `purchasing_steps` (`request_approval`/`po_approval`/`send_po` can be set away from `manual`,
  read in `purchasing/service.py:23`), `quote_discount_free_pct` (any discount below it skips the discount approval,
  `sales/pricing.py:69`), `expense_routing` (`president_final`, `over_budget_role`), `expense_policy`,
  `three_way_match_tolerance`, `petty_cash_rules` (`max_disbursement_minor`), `liquidation_rules`, `bank_match_tolerance`,
  `commission_policy`, `commission_plan`, `payroll_config`, `statutory_tables`, `leave_policy`, `parallel_run`,
  `offline_sync` (`max_age_hours`, which decides what goes to HR review), `sop_day`, `location`-adjacent
  `visit_checkin_radius_m` and `service_checkin_radius_m`, `place_customer_radius_m`, `pm_parts_quote_mode`,
  `notification_channels`, `loss_reasons`, `activity_feed`.
- Exploit: `PUT /api/admin/rules/quote_discount_free_pct {"value": 100, "reason": "x"}` by a non-super admin makes every
  discount "free", so a rep can quote anything at any price with no approval. Same pattern for purchasing and expenses.
- Fix: invert the list: every rule is super-only unless it is on a short allow-list of harmless ones (branding, labels,
  targets, templates). Keep a test that fails when a new rule is added without being classified.

## SEC4-3 (medium, proved) Portal invite links can be read by any sales editor, and the mock-mail gate ignores `mock_allowed()`

- Where: `backend/app/modules/portal/access.py:591-602` (`GET /portal/admin/mock/invite-mail`, `require("sales","edit")`,
  gate `config.DEMO_LOGIN and mode() == "mock"`); `backend/app/modules/auth/router.py:503-514` (`mock/reset-mail`, same
  gate, super admin only); `auth/router.py:355-357` and `portal/access.py:373-380` (passwordless `demo-login`, gate
  `config.DEMO_LOGIN` only).
- Wrong: P27 made `startup_checks.mock_allowed()` (DEMO_LOGIN and APP_ENV not hosted) the one gate for mock things that
  trust the caller, but these four routes still test `DEMO_LOGIN` alone. The Emergent staging runs `APP_ENV=staging` with
  `DEMO_LOGIN=true` and the mock mailbox, which is allowed by the startup guard. There: (a) any sales rep reads the newest
  invite or reset link for any portal user of any company, sets a password with it and signs in to the portal as that
  customer user (the endpoint is not even scoped to the rep's companies); (b) `POST /auth/demo-login {"user_id":"usr_admin"}`
  signs anyone on the internet in as the super admin without a password, and `POST /portal/demo-login` does the same for
  portal users.
- Exploit (proved on the dev backend): as `rep.ph` the route answered `404 No invite email` (the lookup ran) instead of
  403 for a customer in another company's portal domain.
- Fix: gate all four on `mock_allowed()` (404 otherwise); add them to the P27 test that asserts mock routes are dead on
  hosted environments. Add a startup warning (or refusal) when `APP_ENV` is hosted and `DEMO_LOGIN` is on and
  super-admin demo accounts exist.

## SEC4-4 (medium, suspected) Inbound email is trusted by its From header: a forged sender makes the AI draft a quotation and reserve stock

- Where: `backend/app/modules/comms/inbox.py:128-177` (`process`/`automate`), `comms/rfq.py:87-127,130-150`
  (`draft_from_message` -> `_create` as `AI_USER`), sender matching in `comms/routing.py`; `integrations/m365/graph.py`
  mailbox poll. No SPF, DKIM or DMARC check exists anywhere (`grep -i "dkim|spf|authentication-results"` finds nothing).
- Wrong: a message whose From address equals a known contact is `sender.type == "customer"`. With `draft_quotation` on
  `auto` (the shipped `automation_matrix`) and a confident extraction, a draft quotation is created for that customer
  and stock is reserved (14 days, `reservation_hold_days`; line quantity up to 1,000,000, capped only by stock on hand).
  Also `status_update`, `collection_reminder` and `send_reminder` are `auto`.
- Exploit: anyone who knows a customer contact's email address (often printed on websites) mails the shared inbox with
  a forged From and an RFQ for every SKU in stock. The result is a draft quote in the real customer's name and the
  warehouse's available stock locked for two weeks (denial of availability), plus noise tasks for reps.
- Fix: read the authentication result of the mailbox provider (Graph `internetMessageHeaders`, `Authentication-Results`)
  and treat a message that fails or lacks SPF/DKIM/DMARC alignment as `unknown` sender (review, never auto actions); cap
  auto-reserved quantities per message; make `draft_quotation` human-reviewed when the sender was not previously
  authenticated.

## SEC4-5 (medium, proved) No per-user quota on anything that calls a model or opens a long connection

- Where: `modules/ai/agent.py:33` (`/ai/agent/chat`, a multi-call tool loop), `modules/help/router.py:79` (`/help/ask`),
  `modules/dashboard/advisor.py:252` (`/dashboard/ask`), `modules/service/ai.py:293,308`, `modules/activity/router.py:101,483`
  (`feed/interpret`, `brief?refresh=true`), `modules/intel/briefs.py:245`, expense receipt OCR on upload,
  `comms` draft-reply; `modules/events/router.py:12` (`/events/stream`). `core/ratelimit.py` only counts failures on
  public routes. `ai_usage` logs spend but nothing ever refuses.
- Wrong: any signed-in staff account, including the least privileged `staff` role, can loop these with a real provider
  saved in the hub (this dev DB has them) and burn the Anthropic/OpenAI budget, or fill the model rate limit so the
  Teams agent and email triage fail. `GET /events/stream` also has no per-user cap on concurrent streams (each holds a
  200-item queue for 15 minutes), so one account can exhaust memory or file descriptors of the single uvicorn process.
  `POST /geofences/place` and `/geofences/check` do the same for the reverse-geocode provider (cached per point, so a
  grid of coordinates costs Google/Mapbox money, and the Nominatim 1 req/s gate in `integrations/geocode/__init__.py:90`
  is process-wide, so one caller can make every clock-in label time out).
- Fix: a small Mongo-backed token bucket keyed by user and task (for example 30 model calls an hour, 10 agent turns an
  hour, 3 concurrent event streams, 60 place lookups an hour), a daily org-wide spend ceiling in the AI router that
  falls back to mock/queue, and an alert when it trips.

## SEC4-6 (medium, proved) Cost prices and contract values are readable by roles that should not see them

- Where: `backend/app/modules/inventory/router.py:47-70` (`GET /inventory/items`, `/items` rows carry `unit_cost` and
  `currency`; any role with inventory view), `inventory/router.py:126` (`/movements`),
  `backend/app/modules/service/contracts.py:130-150` (`GET /service/contracts` and `/{cid}`: `value_minor`, notes,
  renewal state, for any role with service view).
- Wrong: the landed cost of every part is returned to sales representatives and field service engineers; contract
  values are returned to engineers (the global search already hides contracts from them via `_managers_only`, so the
  intent is clear; the REST routes were missed). Sales reps seeing cost sees margin, which weakens discount control.
- Exploit (proved): `GET /api/inventory/items?limit=1` as `rep.ph` and `fse.ph` returns `unit_cost: 300000`;
  `GET /api/service/contracts` as `fse.ph` returned 194 contracts with `value_minor: 35000000`.
- Fix: drop `unit_cost` (and `currency` of cost) unless the caller can view purchasing or finance; make the contract
  routes follow `is_manager` like the search does. Consider a shared field-level redaction helper used by the export
  datasets as well.

## SEC4-7 (low, suspected) Inventory transfer does not check access to the destination company

- Where: `backend/app/modules/inventory/router.py:189-213` (`transfer`): `ensure_company(user, src["company_id"])` only;
  `dst_loc` is read and used without a company check, and the `transfer_out` and `transfer_in` steps are two separate
  writes.
- Wrong: a user scoped to one company can push stock into a location of a company they cannot access (creating rows
  there with the source's description and cost), and a failure between the two steps leaves units removed and not added.
  I could not prove it: the only demo user with inventory edit has company `*`.
- Fix: `ensure_company` on the destination as well (or require a cross-company transfer role), and do the pair as one
  transaction or a compensating write. Bound `AdjustIn.qty` (`adjust`, line 156, has no limit; an adjustment of
  10**19 raises a 500) and require a sign-off above a threshold, since adjustments mint stock with no approval.

## SEC4-8 (low, proved) Every comms user reads the whole company inbox

- Where: `backend/app/modules/comms/router.py` list and detail routes (`require("comms")` plus company scope only).
- Wrong: `rep.ph`, `fse.ph`, `accountant`, `logistics officer` and the purchasing officer all receive the same 310
  messages with bodies, including `complaint` and `invoice` category mail, supplier threads and internal assignments.
  The routing step already sets `assigned_to` and `department`, but reads ignore them.
- Fix: default to messages assigned to the user, their department or their own customers; managers (comms approve)
  see all.

## SEC4-9 (low, suspected) Presence details reach every module manager in the company

- Where: `backend/app/modules/activity/router.py:508-511` (`_sees_details`: HR view, or approve on field, service or
  sales), `:514-565` (`presence`), `:567-583` (photo).
- Wrong: any sales, service or field manager sees clock-in time, GPS (lat/lng, place), accuracy and the clock-in photo of
  every employee in the company, including finance, HR and the executives, not just their own department. The `presence`
  event is also published with `everyone=True` (`activity/router.py:504`, `hr/me.py:378`), so who is online or clocked in
  reaches people of other companies.
- Fix: restrict details to the Day-check scope (HR, or the department head of that person) and filter the live event by
  company.

## SEC4-10 (low, suspected) Imports: a "validated" batch can be committed by any import admin, twice, and rows can name any company

- Where: `backend/app/modules/imports/router.py:88-111` (`_commit`), `:114-122`, `app/importers/schemas.py:29,91`.
- Wrong: `_commit` reads `status == "validated"` then loops without claiming the batch, so two parallel commits double
  insert; batches are not tied to the uploader or to a company scope; the `employees` importer (salary and pay fields)
  and `price_lists` run under `admin create` with no HR or finance right and are not audited per row, so a delegated admin
  can overwrite pay data in upsert mode. An `.xlsx` upload is parsed by openpyxl with no row cap.
- Fix: claim the batch with `find_one_and_update` (`validated` to `committing`), require the entity's own module
  permission (`hr edit`, `sales create`) and company access per row, cap rows, audit upserts with before and after.

## SEC4-11 (low, suspected) Free-standing approvals

- Where: `backend/app/modules/approvals/router.py:41-63`, `core/approvals.py:130-141`.
- Wrong: any signed-in user can create an approval of any chain type, with any title and reason, addressed to a senior
  role (they receive a notification "Approval needed: <title>"), which is a social-engineering channel ("Pay supplier X,
  CEO already agreed"). With no `company_id` it is stamped with the requester's first company, but a requester whose
  `company_ids` is `["*"]` gets `company_id=None`, and `decide` skips the scope check when the approval has no company.
  The `free_standing` flag is also set in a second update after the insert.
- Fix: require `approvals create` for `POST /approvals`, a visible "free request, no document attached" banner for
  approvers, and set `free_standing` in the insert.

## SEC4-12 (low, proved) Payment recording needs only logistics edit

- Where: `backend/app/modules/logistics/router.py:361-390` (`payment_editor`: logistics edit OR finance edit).
- Wrong: a logistics user can record a customer payment (proof file plus a bank reference they type) against an order's
  invoice, which marks it paid and posts the journal through `finance/hooks.py`, with no finance review or bank
  match. Nothing compares the amount or reference with a bank line.
- Fix: logistics records a "payment claim" that finance confirms, or hold the invoice in `paid_unverified` until a bank
  line matches. At least notify finance and flag the journal.

## SEC4-13 (low, suspected) Client-side time: a clock-in can be back-dated to just inside the review window

- Where: `backend/app/core/offline.py:100-120` (`when`), `activity/sync.py:79-90`, `hr/me.py` clock.
- Wrong: `captured_at` is trusted for age up to `max_age_hours` (72 h): a late arrival that sends `captured_at` 30
  minutes earlier is stored as on time with only an `offline` stamp. The review item is created only when the stamp makes
  the clock-in on time (`note`), which relies on every path remembering to call `offline.review`.
- Fix: for attendance, reject or flag any `captured_at` older than a few minutes unless the device proves it was
  offline (the outbox receipt shows an earlier failed attempt), and keep the server receive time next to it for payroll.

## SEC4-14 (low, proved) Frontend keeps the session token in `localStorage`

- Where: `frontend/src/lib/api.js:5-10,15-20`.
- Wrong: `jb_token` and the media token sit in `localStorage`, readable by any script on the origin. No
  `dangerouslySetInnerHTML` use exists in the app, the CSP and Teams SRI work from P27 help, and the token is bound to a
  server session, so this is a hardening note rather than a hole. The mobile app is fine (`mobile/src/lib/secure.ts`,
  Keychain/Keystore, `AFTER_FIRST_UNLOCK`).
- Fix: if the stack allows it, move the web session to an `HttpOnly; SameSite=Strict` cookie with a CSRF header; otherwise
  keep a strict CSP with no `unsafe-inline` for scripts.

## SEC4-15 (low, suspected) Small robustness items

- `admin/custom.py:162-170`: batch supplier import trusts `lead_time_days` after `str.isdigit()`, which accepts
  non-ASCII digits that `int()` may reject (500); `payment_terms_days` can be negative; supplier rows skip the company
  check when `company_id` is blank.
- `logistics/router.py:361-390`: `amount` is a `Decimal` parsed from text; `1e30` passes `to_minor` and fails at BSON
  encoding after the proof file was already stored (orphan file, 500).
- `logistics/router.py` shipment documents and `files.save` accept the declared content type for the check on `ALLOWED`;
  `looks_like` sniffing covers images only, so a `.docx` or `.xlsx` can be any bytes. Served with a sandbox CSP and
  `attachment` for non-images, so not exploitable today.
- `auth/router.py:152-160`: lockout is per email (5 failures) so anyone can lock any known account out for the lock
  window; the per-IP limit does not help against a rotating set of addresses. Consider a progressive delay plus a
  per-account soft lock that still lets a known device in.

---

## Checked and found fine (no entry)

Route inventory: every route with no user dependency is on the documented public list; 253 write routes refused the
Staff and engineer roles. Cross-company detail fetches (every list with a matching `/{id}` route, PH users against
other companies' rows) returned no row. Portal: every query filters by `customer_code`, pages are capped at 100,
quote and order output is an allowlist, the invite and set-password flows are single use, a customer admin cannot
grant admin unless they are one, and access requests are rate limited. Finance: AP payment scheduling and settlement
use conditional updates and an approved-only gate, periods and journals are manual-only to reverse, company edits
need finance manager. Quotations: price and discount validation and approval flags are server side. HR: self-lock on
own salary and bank fields, payslips filtered by `employee_id`, attendance photos checked per row. Expenses: advance
and fund references are validated against the claimant and company, claims visible to owner and approvers only.
Files: personal entities are restricted, serve headers are safe. Exports: company scoped, `users` export carries no
secrets. Search: `re.escape`, company scope, engineer job scope, module checks per group. Activity: `visible_filter`
on feed, files, comments, reactions; story customer scope checked. The AI agent DENY list covers every money,
approval, payroll, admin and sync route I could match with a pattern sweep of the OpenAPI paths. PDF generation
escapes all user text. Mobile token storage uses SecureStore.
