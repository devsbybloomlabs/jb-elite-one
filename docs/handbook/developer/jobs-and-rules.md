# Jobs and rules

The in-process scheduler, the full job list, the rules engine that holds every business value, placeholder rules and the authority matrix.

Code: `backend/app/core/jobs.py`, `backend/app/rules/`, `backend/app/seed/rules.py` and per-module `rules.py` files.

## Scheduler

Emergent has no worker process, so APScheduler runs inside the API process (`AsyncIOScheduler`, timezone from `TIMEZONE`).

- `jobs.register(name, func, description=, ttl=600, **cron_kwargs)` at import time adds a job. `jobs.start()` (called in the app lifespan) schedules all of them as cron triggers unless `JOBS_ENABLED=false`.
- **Lock per job.** Each run takes a document in `locks` (`_id: "job:<name>"`) with an expiry (`ttl`). If it is held, the run returns `skipped`. This stops duplicate runs when Emergent scales out. It is a per-job lock, not a single elected leader. The lock is not re-entrant, so a manual "run now" during a scheduled run is skipped.
- Every run writes a `job_runs` row (status, result or error, owner, trigger). An exception is recorded and never kills the scheduler.
- Super Admin has a Jobs page (`frontend/src/pages/admin/Jobs.jsx`) for status and manual runs.

> **Warning** Jobs are idempotent by design (one conditional update or unique key per effect). Keep new jobs that way: they can run twice after a restart.

## Job list

Times are company time (`TIMEZONE`, default Asia/Manila). Verified against `jobs.register` calls.

| Job | Schedule | Purpose |
|---|---|---|
| `fx_rates` | 09:15 and 18:15 | Pull BSP reference rates |
| `approval_sweep` | every 30 min | Approval reminders and escalation |
| `reservation_expiry` | hourly at :05 | Release expired quote reservations |
| `reorder_sweep` | 07:30 and 13:30 | Low-stock alerts, auto purchase requests |
| `quote_follow_ups` | 09:00 | Follow up open quotations |
| `customer_updates` | 10:00 | Customer order updates every 5 days |
| `delay_check` | hourly at :45 | Delayed orders, missed supplier dates |
| `email_poll` | every 5 min | Read and sort new email |
| `support_retry` | every minute | Retry queued Teams messages |
| `deal_matching` | 02:30 | Match POs to visits and forecasts |
| `finance_sync` | 01:30 | Post what finance hooks missed |
| `trial_balance` | 01:45 | Drift check |
| `finance_analyst` | 06:30 | AI-05 flags |
| `collection_reminders` | 08:00 | Payment reminders |
| `expense_liquidation` | 06:15 | Advance liquidation sweep |
| `hr_attendance_close` | 00:45 | Mark no-record days absent |
| `hr_cert_expiry` | 07:15 | Certification alerts |
| `kpi_commission_draft` | 02:15 | Draft monthly commission run |
| `service_sla_check` | every 15 min | SLA warnings and breaches |
| `service_pm_schedule` | 06:30 | PM reminders and work orders |
| `service_contract_renewals` | 07:00 | Renewal flags |
| `forecast_snapshot` | 23:40 | Daily forecast snapshot |
| `supplier_performance_check` | Mondays 06:15 | Supplier flags |
| `courier_tracking_sweep` | hourly at :20 | Shipment tracking |
| `competitor_visit_sweep` | 19:15 | Competitors from visit notes |
| `market_data_sweep` | 05:45 | Market signals |
| `ceo_daily_digest` | 19:00 | CEO digest |
| `existing_data_sync` | 02:00 | Sync from current systems (no source yet) |
| `visit_reminders` | every 5 min | Push before planned visits |

## Rules engine

Every Rulebook-driven value is a document in `rules` (`_id` is the key), versioned and editable in Super Admin > Rules.

- Read: `await rules.get(key, default)`. Reads are cached 2 seconds per process (`CACHE_SECONDS`); `put` clears the cache at once, so an edit in another worker shows within 2 s. Callers get a deep copy.
- Write: `await rules.put(key, value, user, reason)` runs the registered `@validator(key)`, bumps `version`, stores the old row in `rules_history` and audits the change.
- Seed: `rules.seed(db, key, value, category=, label=, description=, placeholder=)` inserts only when missing, so seeding never overwrites an edit. Core rules are in `seed/rules.py`; modules seed their own (`expenses`, `hr`, `kpi`, `service`, `intel`, `portal`, `marketing`, `public`, `devices`).
- Categories seen in the UI: approvals, ai, sales, service, hr, expenses, finance, kpi, mobile, platform, purchasing and others.

Examples of keys: `authority_matrix`, `automation_matrix`, `ai_confidence_threshold`, `ai_redaction`, `feature_flags`, `quotation_validity_days`, `reservation_hold_days`, `visit_checkin_radius_m`, `billing_milestones`, `expense_policy`, `payroll_config`, `service_sla`, `dispatch_policy`, `website_inquiry`, `mobile_push`, `location_tracking`.

## Placeholder rules

A value the client has not confirmed carries `placeholder: True` and shows as PLACEHOLDER in the UI until JB Elite enters its rulebook (client input 3). Developers should:

1. Pick a sensible default, seed it with `placeholder=True`, and keep building. Never block on missing client information.
2. Note it in `docs/CLIENT-BLOCKERS.md` with what it unblocks.
3. Read it through `rules.get`, never hardcode it.

All P7 rules (`intel/rules.py`), P5 statutory tables (`hr/statutory.py`), the chart of accounts, tax rates, bank column layout and machine parser layouts are placeholders.

## Feature flags

The `feature_flags` rule switches a module off per environment: its tab is hidden and its API, exports and files close too (`rbac.require` returns 403; `admin` stays on). Use this so client demos show only finished work.

## Authority matrix

`rules/authority.py` holds `DOC_TYPES` and `DEFAULT_MATRIX`: per document type, ordered tiers `{up_to, approver_role}` (or `up_to_pct` for discounts).

- Doc types: expense, purchase, payment, discount, journal, cash_advance, leave, overtime, payroll, commission, admin_request, pm_parts_quote.
- The chain is every tier up to and including the first whose limit covers the amount. Amounts compare in PHP at BSP rates. `dept_manager` resolves to the requester's department head role (`department_heads` rule).
- `approvals.request` skips the requester's own tier by default and falls back to the CEO when nothing is left; `extra_roles` append more steps (over-budget expenses, President sign-off).
- Locked, always-human AI actions are separate: see [ai.md](ai.md).
