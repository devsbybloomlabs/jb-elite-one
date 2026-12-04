# Super admin guide

This guide is for JB Elite's super admins and Bloom DevLabs support. It covers the **Super admin** tab in the web
app (sidebar **Super Admin**, route `/admin`) and the go-live switches that sit outside it. Only the `super_admin` role can change anything here; the CEO can view it read-only.
Every change made here is written to the audit trail.

The tab has nine sections: **Users**, **Roles**, **Rules & approvals**, **Audit trail**, **Data import**,
**Exchange rates**, **Jobs**, **AI usage** and **Announce**.

## Users

### How to invite a user
1. Open **Super Admin** > **Users** and click **Add user**.
2. Enter **Email** and **Name**, pick a **Department** (or "None (management)").
3. Tick one or more **Roles** and the **Companies** the person works for (JB Elite Philippines, Thailand, Singapore,
   USA, or **All companies**). Company scope limits which records they see in every module.
4. Tick **Require multi-factor sign-in** for anyone handling money, payroll or approvals.
5. Click **Create user**. A temporary password is shown once. Send it through a private channel; the person must
   change it at first sign-in.

### How to edit, deactivate or reset a user
Click the user's row in the list (search by name or email). Then:
- Change roles, companies or department and click **Save changes**. The user is signed out so the new access
  applies at once.
- **Reset password** shows a new temporary password once and signs them out.
- **Reset MFA** clears their authenticator; they set it up again at the next sign-in. Use it when someone loses
  their phone.
- **Deactivate** signs them out everywhere and blocks sign-in. **Reactivate** restores access. Records they
  created stay.

Guards: you cannot deactivate yourself, and the system always keeps at least one active super admin.
Customer portal users are not managed here; staff manage them on the customer page (**Sales & CRM** > **Customers** > customer >
**Portal access**). See the Customer portal guide.

## Roles and permissions

### How permissions work
Each role grants actions per module. The actions are `view`, `create`, `edit`, `approve`, `delete` and `export`.
The seeded roles use three levels:

| Level | Actions | Typical use |
|---|---|---|
| LEAD | view, create, edit, approve, export | Managers: sign off and see the whole team |
| WORK | view, create, edit, export | Staff doing the work |
| VIEW | view | Read-only, for example the CEO on Marketing |

A module tab appears in the sidebar only when the role has `view` on it. The CEO has view, approve and export on
every module. Some modules narrow data further (engineers see only their own jobs; every query respects company
scope).

### How to change a role
1. Open **Super Admin** > **Roles** and pick the role on the left.
2. Tick or untick the boxes in the module x action grid. A tick with a tooltip "Granted by an all-modules rule" comes
   from a wildcard grant.
3. Tick **Require MFA** to force multi-factor sign-in for everyone with the role.
4. Click **Save role**. Users see the change on their next page load.

Roles marked **system role, locked** (for example Super Admin, CEO, Finance Manager) cannot be edited, so JB Elite
cannot lock itself out. To vary one, create a new role: type a **New role name**, click **Add**, set its grid and
assign it to users. The seeded role hierarchy is a placeholder until JB Elite confirms its organisation chart.

## Rules engine

### What the rules are
Business settings live in rules rather than code: approval chains, AI automation, discount limits, SLAs, payroll
tables, credit amounts, portal visibility and about seventy more. Open **Super Admin** > **Rules & approvals**. The left
list shows every rule by label; an amber dot marks a PLACEHOLDER ("awaiting JB Elite's rulebook").

### How to edit a rule value
1. Pick the rule on the left. The editor shows its label, description, version and last change.
2. Change the value. Three rules have their own forms (**Authority matrix**, **Automation matrix**, **Feature
   flags**); the rest use a JSON editor that says "Not valid JSON yet." until the text parses.
3. Fill in **Reason for change (goes in the audit trail)**. It is optional but always write one; auditors read it.
4. Click **Save**. The change applies at once and the previous version is kept under **Previous versions**.

### PLACEHOLDER rules must be confirmed before go-live
Almost every rule was seeded with sensible starting values marked **PLACEHOLDER** (shown with an amber badge and the
note "These are starting values. Replace them with JB Elite's rulebook, then save as confirmed."). For each one:
1. Agree the real value with the JB Elite owner (finance, HR, sales, service). The open inputs are tracked in
   `docs/CLIENT-BLOCKERS.md`.
2. Enter it, write the reason (for example "Confirmed by CFO 2026-12-10") and click **Save as confirmed**. The badge
   goes away.

Go-live check: the rules list should show no amber dots. Pay special attention to rules that move money or affect
people: `authority_matrix`, `payroll_config`, `expense_policy`, `expense_budgets`, `commission_policy`,
`quote_discount_free_pct`, `service_sla`, `portal_visibility`, `location_tracking` and `bloom_credits`.

### How to set approval chains (authority matrix)
**Authority matrix** sets who approves what, by amount. Document types: Expenses, Purchases, Payments, Discounts,
Manual journals, Cash advances, Leave, Overtime, Payroll runs, Commission runs, Admin requests and PM parts
quotations.
- Each line is a tier: **Up to (PHP)** (or **Up to %** for discounts) and an **Approver** role. The last line
  covers "Anything above" (or "Every amount" when it is the only tier).
- **Requester's department head** routes to the head set in the **Department heads** rule.
- Click **+ Add tier** to insert a tier, **Remove** to drop one.
- **Reminders and escalation**: **Remind after (h)**, **Escalate after (h)** and **Escalate to**. The
  `approval_sweep` job applies them every 30 minutes.

A requester never approves their own request; the chain skips to the next tier.

### How to control what the AI may do (automation matrix)
**Automation matrix** lists every AI action (draft replies, categorise email, triage tickets, read receipts,
forecast shortfall actions and so on). For each:
- Mode **AI acts alone** or **Person approves**.
- **Threshold**: with AI acts alone, a result below this confidence goes to a person anyway (blank uses the
  `ai_confidence_threshold` rule).
- **Review by**: the role that reviews it.

Actions marked **always needs a person** (pricing exceptions, discounts above limit, new commercial commitments,
payments and journal adjustments) are locked to human approval and cannot be switched to auto. Customer-facing
replies are always sent by a person.

## Feature flags

### How to hide a module tab
Open **Rules & approvals** > **Feature flags** and switch a module off, add a reason and **Save**. The tab disappears
from the sidebar for everyone in this environment (Admin itself cannot be hidden). This only hides navigation; role
permissions still control what people may do, so remove permissions too if access must be blocked. Use it to keep
unfinished or unused modules out of the way at go-live.

## Branding and notifications
- **Branding** rule (JSON): `app_name`, `primary_color` (JB blue `#1F99DD`), `logo_url`, and the "Powered by Bloom
  DevLabs" line with `powered_by_modules` (shown on Marketing).
- **Notification channels** rule: which notification tiers go to in-app, email and push.
- **Announce** sends a message to everyone: pick a **Tier** (Admin, Urgent, Standard), a **Title** and **Message**,
  then **Send**. Urgent also goes by email and push.

## Jobs

### What runs when
Background jobs run inside the backend (no separate worker; a database leader lock stops duplicates). **Super Admin** >
**Jobs** lists each job with its **Schedule**, **Last run** (ok or failed) and a **Run now** button. Times are company
time (`TIMEZONE`).

| When | Jobs |
|---|---|
| Every minute | `support_retry` (Teams messages) |
| Every 5 min | `email_poll`, `visit_reminders` |
| Every 15 min | `service_sla_check` |
| Every 30 min | `approval_sweep` (reminders and escalation) |
| Hourly | `reservation_expiry` (:05), `courier_tracking_sweep` (:20), `delay_check` (:45) |
| 00:45 | `hr_attendance_close` |
| 01:30 / 01:45 | `finance_sync`, `trial_balance` |
| 02:00 / 02:15 / 02:30 | `existing_data_sync`, `kpi_commission_draft`, `deal_matching` |
| 05:45 | `market_data_sweep` |
| 06:15 / 06:30 | `expense_liquidation`; `finance_analyst`, `service_pm_schedule` |
| 07:00 / 07:15 | `service_contract_renewals`, `hr_cert_expiry` |
| 07:30 and 13:30 | `reorder_sweep` |
| 08:00 | `collection_reminders` |
| 09:00 | `quote_follow_ups` |
| 09:15 and 18:15 | `fx_rates` (BSP reference rates) |
| 10:00 | `customer_updates` (5-day order updates) |
| 19:00 / 19:15 | `ceo_daily_digest`, `competitor_visit_sweep` |
| 23:40 | `forecast_snapshot` |
| Mondays 06:15 | `supplier_performance_check` |

A red **Last run** means the job failed; check the backend log, fix the cause, then **Run now**. Jobs only run when
`JOBS_ENABLED` is on.

## Audit trail
**Super Admin** > **Audit trail** shows every write: **When**, **Who** (person, AI or system), **What** (action and
record), **Why** (the reason given) and **Changes** (old and new values). Filter by **Action starts with** (for
example `rule.` or `auth.login`), **Entity** (user, rule, expense) and **Actor** (Anyone, People, AI, System), then
click **Filter**. Export with **CSV** or **Excel**. The audit log cannot be edited or deleted from the app.

## AI usage and failures
**Super Admin** > **AI usage** shows the provider (**Claude (live)** or **mock (no model calls)**), and per task the
**Model**, **Calls**, **Failed**, **Input tokens** and **Output tokens** for the last 7, 30 or 90 days. Model calls
are billed to JB Elite's own AI provider account. Every model call and failure is logged. If one source fails 3
times within 15 minutes, super admins get an urgent "Repeated failures" notification that links here. The AI
provider is set by `AI_PROVIDER` (`mock` or `claude`) with `ANTHROPIC_API_KEY`, `AI_MODEL`, `AI_MODEL_FAST` and
`AI_FALLBACKS`.

## Data import and templates

### How to import data
1. Open **Super Admin** > **Data import** and choose **What are you importing?** (Customers, Customer contacts, Installed
   equipment, Suppliers, Inventory, Price lists, Employees). Import customers before contacts and equipment.
2. Click **Template** to download the column layout, fill it in, then **Upload .xlsx or .csv**.
3. Read the check: valid rows and each problem by row and field. Nothing is saved yet.
4. Choose **Existing records**: **Skip them** or **Update them**, then click **Import N rows**. Rows with problems are
   left out.
5. The batch list shows each import with status validated, committed or rolled back. **Undo** reverses a committed
   batch.

## Exchange rates
**Super Admin** > **Exchange rates** shows the stored BSP reference rates (PHP per unit) and a converter. **Pull latest
rates** fetches now instead of waiting for the `fx_rates` job. Every converted figure in the app records its rate
date.

## Go-live checklist (environment)
These are set by Bloom DevLabs on the server, not in the app:
- `DEMO_LOGIN=false`. With it on, the sign-in pages show one-click demo buttons (staff, portal and mobile). It must
  be off for go-live.
- `MFA_ENFORCE=true` and a long random `JWT_SECRET`; `FIELD_ENCRYPTION_KEY` set and backed up.
- `CORS_ORIGINS` set to the app and website origins, never `*`.
- `SEED_ADMIN_PASSWORD` changed, and demo `*@jbelite.demo` users deactivated once real users exist.
- Live adapters switched on only when proven: `AI_PROVIDER`, `M365_MODE`, `BLOOM_MODE`, `PUSH_MODE`.
- No amber PLACEHOLDER dots left in **Rules & approvals**.

## Who to ask
- Business values for rules (approval limits, payroll, SLAs, credits): the JB Elite owner of that area, then record
  them with **Save as confirmed**.
- Server settings, failed jobs, AI provider or anything not fixable from this tab: Bloom DevLabs support.
