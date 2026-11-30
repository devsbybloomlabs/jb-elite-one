# P6 build brief (Service & Field Engineering)

Read first: `CLAUDE.md` (project facts, traps, module rules), `docs/architecture.md`, scope rows in
`docs/plan/phase-06-service.md`. Patterns to copy: `backend/app/modules/hr/*`, `modules/expenses/*` (P5),
`modules/field/visits.py` (GPS check-in), `modules/support/tools.py` (tickets created from Teams).

## Ground rules
- **Ports:** JB Elite runs on backend **:8011** and frontend **:3011** in this session (8001/3000 belong to another
  project; do not touch them). API tests: `BACKEND_URL=http://localhost:8011 backend/.venv/bin/python -m pytest tests/<file>`.
  E2E: `cd e2e && E2E_API_URL=http://localhost:8011 E2E_WEB_URL=http://localhost:3011 DEMO_LOGIN=true npx playwright test <spec> --output=test-results-<you>`.
  The backend reloads on save. Do not start or kill servers.
- **File ownership is strict.** Only edit files you own (below). Need something from another owner's file? Write it
  in your final report; do not edit it.
- Never commit. The lead commits.
- Unknowns: assume or use a PLACEHOLDER rule (already seeded in `modules/service/rules.py`); list them in your report.
- Every route: `require("service", action)` from `app.core.rbac`; writes call `audit.log`; lists that make sense
  as exports call `export.register`. Money in integer minor units. Datetimes stored as UTC `datetime`
  (`app.core.ids.now()`), dates as `YYYY-MM-DD` strings.
- Money-moving or state-claiming changes are **single conditional updates** (`update_one({"_id": id, "status": <expected>}, ...)`
  and check `modified_count`); QA has proven races before.
- Engineers (role `service_engineer`, service WORK) only see their own tickets/work orders: use
  `common.ticket_filter(user)` / filter work orders by `engineer.id`. Managers: `common.is_manager(user)`.
- Engineers lack the `hr` and `sales` permissions: read `employee_skills`, `certifications`, `attendance`,
  `leave_requests`, `customers`, `inventory_items` collections directly instead of calling those routes.
- Users: `usr_svcmgr` (service@, service_manager, all companies), `usr_fse_ph` (fse.ph@, JBE-PH),
  `usr_fse_th` (fse.th@, JBE-TH). Password from `SEED_ADMIN_PASSWORD` in backend/.env (tests use `tests/conftest.py`).

## Foundation already in place (lead)
- `modules/service/rules.py`: rules `service_sla`, `pm_policy`, `pm_parts_kits`, `pm_parts_quote_mode`,
  `contract_renewal`, `dispatch_policy`, `repair_policy`, `service_checkin_radius_m` (+ validators), `PRIORITIES`.
- `modules/service/common.py`: `STATUSES`, `TRANSITIONS`, `OPEN_STATUSES`, `SOURCES`, `WO_STATUSES`, `WO_OPEN`,
  `is_manager`, `ticket_filter`, `get_ticket`, `check_priority`, `sla_due(created_at, priority, tier)`,
  `active_contract(customer_code, serial_no)`, `engineers(company_id)`.
- `modules/service/router.py` mounts each sub-module's `router` under `/api/service`; `ensure_indexes` there
  (collections `tickets`, `work_orders`, `service_reports`, `service_contracts`, `pm_schedules`, `engineer_positions`).
  If you need another index, put it in your report.
- Authority doc type `pm_parts_quote` (service_manager up to PHP 250k, then sales_manager). Gateway actions
  `ticket_triage` (auto), `false_urgency` (human_required, service_manager), `technical_query` (auto).
- Support's Teams `create_ticket` notification now links to `/service/tickets/{id}`.
- `seed/p6.py` calls the per-agent seeders (below) once; runs when no ticket has `seed: "p6"`.

## Ticket document (`db.tickets`, shared contract)
Existing Teams tickets have: `_id tkt_*`, `number` (seq "TK"), `customer_code`, `customer_name`, `contact_id`,
`company_id`, `subject`, `description`, `priority` (normal/high), `status` "open", `source` "teams",
`conversation_id`, `created_at`. KPI-06 reads `assigned_to{id,name}`, `created_at`, `first_response_at`,
`resolved_at`, `status`, `company_id`; P5 seeded history tickets have `source: "history"`, `seed: "p5"`.
P6 adds (all optional on old docs, code must tolerate missing):
`serial_no`, `machine{serial_no, model}`, `contract_id`, `sla{response_due_at, resolution_due_at, tier, warned[], breached[]}`
(missing on old docs: compute lazily with `common.sla_due`), `assigned_to{id,name}`, `assigned_at`, `started_at`,
`resolved_at`, `closed_at`, `reopen_count`, `notes[{at, by{id,name}, text}]`, `events[{at, by, type, ...}]`,
`ai{at, likely_causes[], steps[{step, why}], similar[{id, number, subject, resolution}], manuals[{id, title}],
false_urgency{flag, reason, review_id, status}}`, `work_order_ids[]`, `report_ids[]`, `first_time_fix` (bool|None).

## API contract (`/api/service`), owner in brackets

### Agent A: tickets, AI, dispatch, engineers, CSX-05
- [A] `GET /tickets?status=&priority=&q=&company_id=&assigned_to=&serial_no=&open=true` -> `{items,total}` (sorted newest; `q` searches number/subject/customer_name/serial_no)
- [A] `POST /tickets` `{customer_code, serial_no?, subject, description, priority, source: staff|portal|email, contact_id?}` -> ticket. Validates customer + serial belongs to it; sets machine, contract (`active_contract`), SLA, then runs triage (AI suggestions + false-urgency check). `source: portal` is the seam for CSX-05's portal (P8a).
- [A] `GET /tickets/{id}` -> ticket + `machine` (installed_equipment doc), `history` (past tickets on the serial, newest first, max 20), `contract`, `work_orders` (summaries), `reports` (summaries), `sla_state` (`ok|at_risk|breached`, minutes left).
- [A] `PATCH /tickets/{id}` `{priority?, subject?, description?, serial_no?}` (manager; priority change recomputes SLA, audited)
- [A] `POST /tickets/{id}/status` `{status, note?}` follows `TRANSITIONS`; reopen (resolved/closed -> in_progress) increments `reopen_count`, sets `first_time_fix=False`.
- [A] `POST /tickets/{id}/notes` `{text}`; the first staff note/assign sets `first_response_at`.
- [A] `POST /tickets/{id}/troubleshoot` -> recomputes and returns `ai` (SVC-02, AI-03): machine history, past tickets on same model/serial (resolutions from `service_reports`), `db.knowledge` entries matched by keyword; via `app.ai.llm.structured` (add mock branches in `ai/mock_rules.py`) and `gateway.decide("ticket_triage", ...)`.
- [A] False urgency (SVC-02): on create/priority raise to high/critical, if the customer has >= `repair_policy.false_urgency_min_history` past high/critical tickets and most were resolved as minor (report `severity: minor` or resolved < 4h with no parts), call `gateway.decide("false_urgency", ...)`; `@gateway.on_resolved("false_urgency")` approved -> downgrade priority to normal and recompute SLA; store `ai.false_urgency`.
- [A] `POST /ai/assist` `{question, serial_no?, model?}` -> `{answer, steps[], sources[]}` (AI-03 Technical Support Assistant for engineers).
- [A] `GET /tickets/{id}/dispatch` -> `{required_skill, candidates:[{user_id, name, company_id, score, skill, skill_level, certifications[], distance_km, open_jobs, available, on_leave, reasons[]}]}` best first (SVC-03). Skill from machine model (map model -> skill name, see `seed/p5_hr.py` ~:200-240 skill names, placeholder map), level from `employee_skills` joined via `employees.user_id`, valid certs, availability = not on approved leave today, attendance not absent, open jobs < `dispatch_policy.max_open_jobs`; distance with `app.modules.field.common.distance_m` from the engineer's last `engineer_positions` row to `customers.lat/lng`. Weights from `dispatch_policy`.
- [A] `POST /tickets/{id}/assign` `{engineer_id, override_reason?}` -> ticket. Manager only. If not the top available candidate, `override_reason` required (audited `ticket.dispatch_override`). Conditional update on status in (open, triaged, assigned, on_hold). Notifies the engineer (`notify`, urgent for high/critical, link `/service/tickets/{id}`) (SVC-04 notifications).
- [A] `GET /engineers` -> `[{user_id, name, company_id, status: available|on_job|on_leave|absent, open_jobs, position{lat,lng,at}|null, skills[]}]`
- [A] `GET /map?company_id=` -> `{engineers:[{user_id,name,lat,lng,status,open_jobs}], tickets:[{id,number,customer_name,lat,lng,priority,status}], heat:[[lat,lng,weight]]}` (SVC-04)
- [A] `POST /me/location` `{lat, lng, accuracy_m?}` (engineer ping; inserts `engineer_positions {user_id, name, company_id, lat, lng, accuracy_m, at, source}`); `GET /me/jobs` -> `{tickets[], work_orders[]}` for the signed-in engineer.
- [A] CSX-05: Teams support tool `technical_query(client, question, serial_no?)` in `modules/support/tools.py` (`TOOLS`, `RUNNERS`), `modules/support/matrix.py` `DEFAULT_SUPPORT_MATRIX` mode `auto`, mock regex in `ai/mock_rules.py` `tool_call`; answers from the same troubleshooting helper scoped to the client's own machines and offers to open a ticket.
- [A] Seed `seed/p6_tickets.py: async def seed(db)`: engineer positions (PH/TH near their customers), ~15 tickets on seeded equipment (`installed_equipment`) in every status incl. two customers with a false-urgency pattern (several past "high" tickets resolved fast as minor), all with `seed: "p6"`; leave work orders and reports to B (B's seeder runs after yours and may look up your tickets by `seed: "p6"`).
- Files A owns: `modules/service/{tickets,ai,dispatch,engineers}.py`, `seed/p6_tickets.py`, `ai/mock_rules.py`, `modules/support/{tools,matrix}.py`, `tests/test_service.py` (+ update `tests/test_support.py` only for the new tool).

### Agent B: work orders, reports, metrics, SLA, PM, contracts, digest seam
- [B] `GET /work-orders?status=&engineer_id=&type=&from=&to=&ticket_id=` (engineers: own only); `POST /work-orders` `{ticket_id? , pm_schedule_id?, type: repair|pm|install, engineer_id, scheduled_start (ISO datetime), scheduled_end, notes?}` number seq "WO"; ticket must be assigned (assigning the WO engineer also sets the ticket's `assigned_to` if empty via a conditional update on `db.tickets`, allowed); `GET /work-orders/{id}`; `PATCH /work-orders/{id}` reschedule/engineer (manager, scheduled only); `POST /work-orders/{id}/cancel`; `GET /schedule?from=&to=&engineer_id=` -> rows per engineer per day (SVC-05).
- [B] `POST /work-orders/{id}/check-in` multipart `photo`, `lat`, `lng`, `accuracy_m` (copy `field/visits.py` check-in incl. accuracy slack; radius `service_checkin_radius_m`; customer pin from `customers.lat/lng`): status scheduled/en_route -> on_site, `repair_start`, ticket `started_at` + status `in_progress` (conditional), inserts an `engineer_positions` row (source `checkin`).
- [B] `POST /work-orders/{id}/report` `{findings, actions, root_cause?, severity: minor|major|critical, parts_used:[{sku, qty}], fixed: bool, follow_up?, customer_signoff_name, repair_end?}` (+ optional photos via a separate multipart `POST /work-orders/{id}/report/photos` or the same endpoint) -> `service_reports {_id rpt_*, number seq "SR", work_order_id (unique), ticket_id, engineer, customer_code, customer_name, company_id, serial_no, repair_start, repair_end, duration_minutes, ..., digest_date, created_at}`; WO -> completed; if `fixed` ticket -> resolved (`resolved_at`, `first_time_fix` = no reopen and this is the ticket's only completed WO); if not fixed ticket stays in_progress with `needs_follow_up`. Fixed repair/PM sets the PM schedule's `last_done` and `next_due` (SVC-09). Only the WO engineer or a manager; only once (unique index + conditional WO status update) (SVC-06).
- [B] `GET /reports?date=&engineer_id=&ticket_id=`, `GET /reports/{id}`. Digest seam: `modules/service/reports.py: async def digest_items(day: str) -> list[dict]` (`{id, number, engineer, customer_name, serial_no, summary, fixed, severity}`); add `service_reports_today` (list, max 10) + `service_open_tickets` / `service_sla_at_risk` counts to `/api/dashboard` in `modules/dashboard/router.py` (only when the user can view service or is ceo).
- [B] `GET /metrics?from=&to=&company_id=` -> `{summary:{tickets, resolved, response_minutes, resolution_hours, repair_hours, first_time_fix_pct, repeat_failures, sla_breaches, sla_met_pct}, by_engineer:[{user_id, name, tickets, resolved, response_minutes, resolution_hours, repair_hours, first_time_fix_pct, jobs_completed, jobs_per_day}], repeat_failures:[{serial_no, customer_name, model, count, ticket_numbers[]}]}` (SVC-07; repeat = another ticket on the same serial within `repair_policy.repeat_failure_days` of a resolution). `export.register` datasets `service_tickets` and `service_reports`.
- [B] SLA (SVC-08): job `service_sla_check` (`jobs.register(..., minute="*/15")`): for open tickets compute state; at `warn_at_pct` of the response or resolution window notify the assignee + service_manager once (record in `sla.warned`), on breach notify urgent once (`sla.breached`), conditional `$addToSet` so it never double-notifies. `GET /sla?state=at_risk|breached|ok` -> tickets with `{response_due_at, resolution_due_at, minutes_left, state}`.
- [B] Contracts (SVC-10): `GET /contracts?status=&customer_code=&expiring_within=`, `POST /contracts` `{customer_code, serials[], start, end, tier: standard|premium, pm_interval_days?, value_minor, currency, notes?}` number seq "SC" (serials must belong to the customer), `GET/PATCH /contracts/{id}`, `POST /contracts/{id}/renew` `{start?, end, value_minor}` -> new contract, old `renewed` (conditional), `POST /contracts/{id}/cancel`. Job `service_contract_renewals` daily: flag `renewal{flagged_at, days_left, stage}` at each `contract_renewal.days_before` stage once, notify service_manager (+ sales rep owning the customer), mark `expired` after end.
- [B] PM (SVC-09/11): `pm_schedules {_id pm_*, serial_no (unique), customer_code, customer_name, company_id, model, interval_days, last_done, next_due, reminders_sent[], work_order_id, quote{id, number, status, approval_id}}`, created for every serial under an active contract (and set after each fixed repair). `GET /pm?due_within=&status=`, `PATCH /pm/{id}` (next_due/interval, manager), `POST /pm/{id}/work-order` (open the PM WO now), `POST /pm/{id}/quote` (prepare now). Job `service_pm_schedule` daily: reminders at `pm_policy.reminder_days_before`, open the PM WO `open_work_order_days_before` ahead (engineer = top dispatch candidate or the last engineer), prepare the parts quotation `quote_days_before` ahead from `pm_parts_kits[model]` or `"*"` via `app.modules.sales.quotations.create_draft(AI_USER-like actor, customer_doc, [LineIn(...)], source={"type": "pm", "id": pm_id})`; then by `pm_parts_quote_mode`: `staff_approval` -> `approvals.request(doc_type="pm_parts_quote", ...)` and `@approvals.on_decided("pm_parts_quote")` sends it (use the quotation send function in `modules/sales/quotations.py`; read it) or marks rejected; `direct_to_client` -> send immediately. Each step idempotent per PM cycle (conditional updates).
- [B] Seed `seed/p6_ops.py: async def seed(db)`: contracts (active, one expiring in < 30 days, one expired), PM schedules (one due in < 21 days so the job makes a quote), work orders for A's seeded tickets in every status, two after-work reports (one dated today so the dashboard shows it), all with `seed: "p6"`. Plus `backend/scripts/reset_p6.py` (copy `scripts/reset_p5.py`): deletes every `seed: "p6"` row and P6 collections, tickets with source != history/teams created by P6, so the next start reseeds.
- Files B owns: `modules/service/{workorders,reports,metrics,sla,pm,contracts}.py`, `modules/dashboard/router.py`, `seed/p6_ops.py`, `scripts/reset_p6.py`, `tests/test_service_ops.py`.

### Agent C: frontend
- Files C owns: `frontend/src/pages/service/*`, `frontend/src/App.js` (route `service/*` with `<Guard module="service">`), `frontend/src/components/layout/nav.js` (`service: {..., path: "/service"}`), `frontend/src/components/biz.jsx` (add a `// P6 service` TONES block only), `frontend/src/pages/Dashboard.jsx` (After-work reports today section + service counts when present), `e2e/tests/service.spec.js`, `e2e/tests/a11y.spec.js` (add `/service` paths), `e2e/tests/rbac.spec.js` (add `usr_svcmgr`, `usr_fse_ph` expectations).
- Pages (reuse `SectionTabs`, `DataTable` with `exportDataset`, `FormDialog`, `useAction`, `Status`, `KeyVals`, `Card`, `PageHeader`, `SkuPicker`, `pages/field/MapView.jsx` for maps):
  - `Service.jsx` tabs: Tickets (`/service`), Dispatch & map (`/service/map`), Work orders (`/service/work-orders`, list + week schedule), PM & contracts (`/service/pm`, two sections incl. renewals and PM quote status), Metrics (`/service/metrics`, KPIs + by engineer + repeat failures), Assistant (`/service/assistant`, AI-03 ask box). Engineers additionally see "My jobs" (`/service/my`), the default tab for them.
  - `TicketDetail.jsx` (`/service/tickets/:id`): header with number, status, priority, SLA countdown chip; machine + contract + history; AI suggestions card (steps, likely causes, similar tickets, manuals, false-urgency banner with review state, "Re-run" button); dispatch card (ranked candidates with reasons, assign button, override reason dialog when not the top one); status actions per `TRANSITIONS`; notes; work orders + reports lists; "Schedule work order" dialog.
  - `WorkOrderDetail.jsx` (`/service/work-orders/:id`): details, GPS check-in button (browser geolocation + photo, like `pages/field/VisitDetail.jsx`), after-work report form (findings, actions, root cause, severity, parts used with `SkuPicker`-like picker, fixed toggle, sign-off name), report view once filed.
  - New ticket dialog (customer, serial picker from the customer's machines; `GET /api/sales/customers/...` needs sales permission, so ask A in the report if you need a service-scoped lookup: assume `GET /api/service/customers?q=` -> `[{code, name, company_id}]` and `GET /api/service/customers/{code}/machines` -> `[{serial_no, model}]` exist; A will add them).
- Build against the contract above; endpoints may land while you work. Check visually in Chrome on http://localhost:3011 (claude-in-chrome tools; log in via the demo buttons) before reporting. `yarn build` must not be run (disk); rely on the dev server compiling without errors (`/tmp/jbe-frontend.log`).
- `e2e/tests/service.spec.js`: one test per feature ID with the ID in the title (SVC-01..11, AI-03), using `loginAs` / `apiAs` from `e2e/support/helpers.js`; field geolocation pattern from `p3-flow.spec.js`.

## Report back
Files changed, endpoints done, deviations from the contract, placeholders assumed, requests for other owners' files,
test results (command + pass count).
