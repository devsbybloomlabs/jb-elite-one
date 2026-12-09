# Admin guide: System (sidebar "Super Admin")

Users, roles, MFA, the rules engine and authority matrix, approvals, audit log, data import, exports, notifications, AI settings and usage, jobs, help center and phone consent.

Roles: the `admin` module is held by Super Admin only. The CEO has no `admin` permission in the seed (explicit module list in `backend/app/seed/roles.py`, `CEO_PERMS`). Feature flags can never hide `admin`.

Full how-to steps: `docs/admin-guide.md` (super admin guide), [getting started](../help-center/getting-started.md) for MFA and account pages.

## Users
- **Route:** `/admin/users`.
- **Roles:** Super Admin.
- **Module:** `admin`
- **Code:** `backend/app/modules/admin/users.py` (`/api/admin/users`), `frontend/src/pages/admin/Users.jsx`
- **What:** invite (email, name, department, roles, companies, "Require multi-factor sign-in"), edit, reset password, reset MFA, deactivate, reactivate. Departments: Sales, Service, Purchasing, Logistics, Finance, HR. Company scope (`company_ids`, `countries`) limits every module's records.
- **Workflow:** a temporary password (`Jb-...`) is shown once; the person changes it at first sign-in. Edits sign the user out so new access applies at once (`token_version`). You cannot deactivate yourself and one active Super Admin always remains. Customer portal users are managed per customer ([customer-portal.md](customer-portal.md)).

## Roles
- **Route:** `/admin/roles`.
- **Roles:** Super Admin.
- **Module:** `admin`
- **Code:** `users.py` (`/api/admin/roles`), `backend/app/core/rbac.py`, `frontend/src/pages/admin/Roles.jsx`
- **What:** a module by action grid (`view`, `create`, `edit`, `approve`, `delete`, `export`) and a **Require MFA** switch. Modules: dashboard, sales, field, inventory, purchasing, logistics, finance, expenses, hr, kpi, service, intel, marketing, comms, support, ai, approvals, admin. A user's permissions are the union of their roles.
- **Workflow:** edit a role, save; users see it on the next page load. Add a new role to vary a seeded one. Delete is blocked while users hold the role.
> **Warning** Only the `super_admin` role is flagged `system` in the seed, so only its permissions are locked and it alone cannot be deleted. The older super admin guide also lists CEO and Finance Manager as locked; the code does not (`backend/app/seed/roles.py` sets `system` only for `super_admin`; `backend/app/modules/admin/users.py` update_role and delete_role check that flag). Make a copy of a role before editing it.

## MFA
- **Route:** `/mfa-setup`, `/account`. **Code:** `backend/app/modules/auth/router.py` (`/auth/mfa/*`), `backend/app/core/security.py`
- **What:** TOTP. Required by seed for Super Admin, CEO, Finance Manager, enforced only when `MFA_ENFORCE=true`. Secrets are stored encrypted. 5 failed sign-ins lock an email for 15 minutes. Use **Reset MFA** when someone loses their phone.

## Rules engine
- **Route:** `/admin/rules`, `/admin/rules/:key`.
- **Roles:** Super Admin.
- **Module:** `admin`
- **Code:** `backend/app/rules/__init__.py` (`get`, `put`, validators), `modules/admin/router.py` (`/api/admin/rules`), `frontend/src/pages/admin/Rules.jsx`
- **What:** every business value is a versioned rule with a label, category and a PLACEHOLDER badge. Saving needs a reason (audited); the old version goes to `rules_history`. Values are cached up to 2 seconds per process. Validators reject bad values.
- **Workflow:** agree the real value with the owner, edit, **Save as confirmed**. Go-live check: no amber dots.
- **Money and people rules to confirm first:** `authority_matrix`, `payroll_config`, `expense_policy`, `expense_budgets`, `commission_plan`, `commission_policy`, `quote_discount_free_pct`, `service_sla`, `portal_visibility`, `location_tracking`, `bloom_credits`.
- Module pages list their own rules; for the full inventory read the labels in the editor (about 70 rules).

## Authority matrix
- **Route:** `/admin/rules/authority_matrix`.
- **Code:** `backend/app/rules/authority.py`, `backend/app/core/approvals.py`
- **What:** per document type, tiers by amount in PHP (converted at BSP rates; discounts by percent). The chain is every tier up to and including the first whose limit covers the amount. Placeholder defaults:

| Document | Tiers |
|---|---|
| `expense` | to 10,000 department head; to 100,000 Finance Manager; above CEO |
| `purchase` | to 50,000 Purchasing Manager; to 500,000 Finance Manager; above CEO |
| `payment` | to 100,000 Finance Manager; above CEO |
| `journal` | to 250,000 Finance Manager; above CEO |
| `cash_advance` | to 20,000 department head; to 100,000 Finance Manager; above CEO |
| `leave`, `overtime`, `admin_request` | department head |
| `payroll` | to 1,000,000 Finance Manager; above CEO |
| `commission` | to 200,000 Finance Manager; above CEO |
| `pm_parts_quote` | to 250,000 Service Manager; above Sales Manager |
| `discount` | to 5% Sales Manager; above CEO |

- `department_heads` maps a department to its approver role (Sales to sales_manager, Service to service_manager, Purchasing to purchasing_manager, Logistics to logistics_manager, Finance to finance_manager, HR to hr_officer).
- Reminders: after 24 h, escalate after 48 h to the CEO (`approval_sweep`, every 30 minutes).

## Approvals
- **Route:** `/approvals`, detail `/approvals/:id`.
- **Roles:** Finance, Sales, Purchasing, Logistics, Service managers and HR Officer (LEAD), Accountant (VIEW), CEO.
- **Module:** `approvals` (inbox and decide routes only need a signed-in user; the step role is checked in `approvals.decide`)
- **Code:** `backend/app/modules/approvals/router.py`, `frontend/src/pages/Approvals.jsx`
- **What:** "Waiting on me" and "My requests". A step needs the step's role (Super Admin can act on any step). Reject needs a comment. Concurrent decisions: the second gets 409. A requester never approves their own request; their tier is skipped, or the CEO decides when nothing remains.
- Documents with decision handlers (PO, payment, journal, payroll, claims and others) must request approval from their own page, not from a free-standing request.

## Automation matrix
- **Route:** `/admin/rules/automation_matrix` (also `ai_confidence_threshold`, `escalation_contacts`). **Code:** `backend/app/ai/gateway.py`
- **What:** per AI action: mode (`auto` or `human_required`), threshold (0 to 1) and reviewing role. Locked: pricing exception, discount above limit, new commercial commitment, payment, journal adjustment.

## Feature flags
- **Route:** `/admin/rules/feature_flags`. **Code:** `backend/app/core/rbac.py` (`module_enabled`, 5 second cache)
- **What:** set a module key to `false` to hide its tab and close its API, exports and files. Roles still decide access when it is on.

## Audit log
- **Route:** `/admin/audit`.
- **Module:** `admin` (view). Code: `backend/app/core/audit.py`, `admin/router.py` (`/api/admin/audit`).
- **What:** every write and sign-in (ok and failed) with actor (person, AI or system), reason and before/after. Filters: action prefix (for example `rule.` or `auth.login`), entity, actor type, dates. CSV and Excel export. It cannot be edited in the app. Monitor `auth.login_failed` for lockout abuse.

## Data import
- **Route:** `/admin/import`.
- **Code:** `backend/app/modules/imports/router.py` (`/api/import`), `backend/app/importers/`, templates in `templates/import/`.
- **What:** Customers, contacts, equipment, suppliers, inventory, price lists and employees: download template, validate (nothing saved), choose skip or update existing, commit, and **Undo** (rollback) a batch. Import customers first. `existing_data_sync` (02:00) syncs from current systems when connected.

## Exports
- **Route:** CSV and Excel buttons on lists; `GET /api/export/{name}`. **Code:** `backend/app/core/export.py`, `modules/export/router.py` (lists use `export.register`).
- **What:** only what the role can see, and it needs the `export` action. Cells starting with `=`, `+`, `-` or `@` get an apostrophe (formula injection guard).

## Notifications and announcements
- **Route:** `/notifications` (everyone), `/admin/broadcast` (Super Admin). **Code:** `backend/app/core/notifications.py`, `modules/notifications/router.py`.
- **What:** tiers `admin` (app and email), `urgent` (app, email, push), `standard` (app), set by the `notification_channels` rule. Announce sends to all roles or chosen roles and users.

## Jobs
- **Route:** `/admin/jobs`. **Code:** `backend/app/core/jobs.py`, `admin/router.py`.
- **What:** each job's schedule, last run and **Run now** (needs `admin` edit). Jobs run in-process (APScheduler) with a Mongo lock so only one instance runs; a manual run during a scheduled run is skipped. They run only when `JOBS_ENABLED=true`, in `TIMEZONE` (default `Asia/Manila`).

The full schedule is in the [scheduler cheat sheet](README.md#scheduler-cheat-sheet).

## Exchange rates
- **Route:** `/admin/fx`. **Code:** `backend/app/modules/fx/router.py`, `backend/app/core/fx.py`.
- **What:** BSP reference rates (PHP per unit), a converter and **Pull latest rates**; converted figures keep their rate date.

## Integrations and keys
- **Route:** `/admin/integrations`. **Code:** `backend/app/modules/admin/integrations.py`, `app/core/integrations.py`, `app/core/settings_store.py`, `frontend/src/pages/admin/Integrations.jsx` and `integrations/`.
- **What:** one card per connection (AI providers, Microsoft 365 mail and Teams, Bloom, email, Expo and web push, maps and place names, banks, couriers, payroll tools, market feed, machine exports, FX, speech to text). Each card has setup steps, fields for keys (saved encrypted, shown masked, effective within seconds, **Clear saved value** to fall back to the server file), **Save**, **Test** and **Monitoring** (uptime, latency, history kept 30 days). Web push has **Generate keys**. A live connection that fails twice in a row alerts every super admin once, and again on recovery; the interval and threshold are the `integration_monitoring` rule (PLACEHOLDER). Steps for staff: [integrations guide](../help-center/integrations.md). Developer detail: [integrations](../developer/integrations.md).

## AI settings and usage
- **Route:** `/admin/ai`. **Code:** `backend/app/ai/llm.py`, `backend/app/ai/router.py`, `modules/admin` (usage), `frontend/src/pages/admin/AiUsage.jsx`.
- **What:** provider mode (`AI_PROVIDER` mock, claude or auto) and the keys (Anthropic, OpenAI, OpenCode, OpenRouter) are set in Integrations; which provider handles which kind of work is the `ai_routing` rule (PLACEHOLDER) with automatic fallback. This page shows calls, failures, tokens and the answering provider per task for 7, 30 or 90 days. Three failures from one source within 15 minutes raise an urgent "Repeated failures" notice. Model calls bill to JB Elite's own provider account. Details: `docs/ai-data-protection.md`.

## Help center admin
- **Route:** `/help` (read-only for staff). **Code:** `backend/app/modules/help/` (`/api/help/guides`, `/search`, `/ask`).
- **What:** there is no editing screen. Guides are markdown in `backend/app/modules/help/guides/*.md` (with `img/`), loaded at startup, so restart the backend after changing one. They live under `backend/` because Emergent deploys only `backend/` and `frontend/`. "Ask" answers cite `doc` sources.

## Devices and location consent
- **Code:** `backend/app/modules/devices/` (`/api/devices`, Expo push tokens and web push subscriptions; people can remove their own phones under Account > Settings), `backend/app/modules/location/` (`/api/location/consent`, `/pings`, `/me`), rules `mobile_push`, `location_tracking` (PLACEHOLDER), `PUSH_MODE` (mock or expo).
- **What:** staff opt in on the phone ([mobile app guide](../help-center/mobile-app.md)); work-hours pings are thinned by the rule's interval. Writes from the app carry an `Idempotency-Key`; never remove that middleware (`core/idempotency.py`). Confirm `location_tracking` with JB Elite and local privacy rules before go-live.

## Security and secrets
- Go-live settings (set by Bloom on the host): `DEMO_LOGIN=false`, `MFA_ENFORCE=true`, `JWT_SECRET` 32+ characters, `FIELD_ENCRYPTION_KEY` set and backed up separately, `CORS_ORIGINS` explicit (never `*`), `SEED_ADMIN_PASSWORD` changed, demo `*@jbelite.demo` users deactivated, no PLACEHOLDER dots left. Outside demo mode the API refuses to start on weak secrets (`core/startup_checks.py`).
- Uploads are limited by type and size (15 MB, 50 MB audio). Backups: `backend/scripts/backup.sh`, `restore.sh`, `verify_restore.py`. See [security](../../security.md) and [runbook](../../runbook.md).
> **Warning** Never rotate `JWT_SECRET` while `FIELD_ENCRYPTION_KEY` is unset: the derived key changes and encrypted MFA secrets, government ids and bank details become unreadable.
