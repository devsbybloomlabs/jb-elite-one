# Admin guide: HR & Payroll (sidebar "HR & Payroll")

Employee records, attendance, leave and overtime, payroll runs and payslips, skills, recruitment, assets, the payroll parallel run, and every person's own self-service (Account > My work).

Roles: the `hr` module is LEAD for HR Officer and Finance Manager, CEO level for the CEO. Everyone signed in can open **Account > My work** at `/account/work` (no module needed, it only shows their own data; `/me/*` redirects there). HR Officer also holds `approvals` LEAD because HR is the department head for leave, overtime and admin requests.

How-to for users: [HR & Payroll guide](../help-center/hr-payroll.md).

## Employees and org chart
- **Route:** `/hr`, detail at `/hr/employees/:id`, org chart at `/hr/org`.
- **Roles:** HR Officer, Finance Manager, CEO (view).
- **Module:** `hr`
- **Code:** `backend/app/modules/hr/employees.py` (`/api/hr`), `frontend/src/pages/hr/Employees.jsx`
- **What:** employee records, departments, manager links. Government ids and bank details are encrypted (`employees.gov_ids_enc`, `bank_enc`, Fernet with `FIELD_ENCRYPTION_KEY`) and masked by default; only HR Officer and Super Admin (`GOV_ID_ROLES`), plus Finance Manager for bank details (`BANK_ROLES`), can reveal them (`hr/common.py`).
> **Warning** Restoring a backup without the same `FIELD_ENCRYPTION_KEY` loses these fields. See [system.md](system.md#security-and-secrets).

## Attendance
- **Route:** `/hr/attendance`.
- **Roles:** HR Officer, Finance Manager.
- **Module:** `hr`
- **Code:** `backend/app/modules/hr/time.py` (`/attendance/board`, `/attendance/import`, `/attendance/summary`)
- **What:** clock records, corrections, import, daily summary.
- **Automations:** `hr_attendance_close` (00:45) marks working days with no time record as absent. Rules: `attendance_policy`.

## Leave and overtime
- **Route:** `/hr/leave`.
- **Roles:** HR Officer, Finance Manager.
- **Module:** `hr`
- **Code:** `hr/time.py` (`on_decided("leave")`, `on_decided("overtime")`), `rules.py`
- **Approvals:** two tiers: the requester's department head (`dept_manager`, resolved from `department_heads`), then HR (`hr_officer`). Nobody approves their own request, so a department head's request goes to HR only and an HR officer's own request goes to the CEO (P21, 2026-12-10). A stored matrix still on the old single tier is moved on startup unless someone edited it. Reminders after 24 h, escalation to the CEO after 48 h (`authority_matrix.reminders`, run by `approval_sweep` every 30 minutes). Entitlements come from `leave_policy`.

## Payroll
- **Route:** `/hr/payroll`, run at `/hr/payroll/:id`.
- **Roles:** HR Officer and Finance Manager prepare; approval by the chain.
- **Module:** `hr`
- **Code:** `backend/app/modules/hr/payroll.py`, `statutory.py`, `inputs.py`, `frontend/src/pages/hr/Payroll.jsx`; tool adapters in `backend/app/integrations/payroll_tools/` (mock)
- **What:** runs are created for a period (and cycle for semi-monthly), **computed** from attendance, leave, overtime, allowances and the payroll inputs queue (expense liquidation deductions, commissions), then **submitted**, approved and marked **paid**. Periods are bounded to 2000-01 through 12 months ahead.
- **Approvals:** `payroll` chain on net pay: up to 1,000,000 Finance Manager, above that CEO. The submitter is skipped from their own tier.
> **Warning** Statutory tables (SSS, PhilHealth and so on, `payroll_config`) are PLACEHOLDER values; Thailand and Singapore values still need confirming. Do not pay real salaries from them.
- **Test note:** `p5-flow.spec.js` pays one off-cycle slot per run; after about 26 runs reset with `cd backend && .venv/bin/python -m scripts.reset_p5`.

## Skills and training
- **Route:** `/hr/skills`.
- **Roles:** HR Officer.
- **Module:** `hr`
- **Code:** `backend/app/modules/hr/talent.py` (`/skills/matrix`, `/trainings`, `/certifications`)
- **What:** skills matrix, trainings with attendance, certifications.
- **Automations:** `hr_cert_expiry` (07:15) alerts HR `cert_expiry_days` (30) before expiry. Dispatch uses the skills matrix ([service.md](service.md)).

## Recruitment
- **Route:** `/hr/recruitment`.
- **Roles:** HR Officer.
- **Module:** `hr`
- **Code:** `talent.py` (`/requisitions`, `/candidates`, `/candidates/{cid}/hire`, `/onboarding`)
- **What:** requisitions, candidate stages, hire (creates the employee and an onboarding checklist from `onboarding_template`).

## Assets and requests
- **Route:** `/hr/assets`.
- **Roles:** HR Officer.
- **Module:** `hr`
- **Code:** `backend/app/modules/hr/admin.py` (`/assets`, `/admin-requests`)
- **What:** company assets (assign, return) and employee admin requests (types in `admin_request_types`).
- **Approvals:** `admin_request` chain: department head.

## Parallel run
- **Route:** `/hr/parallel`.
- **Roles:** HR Officer, Finance Manager.
- **Module:** `hr`
- **Code:** `backend/app/modules/hr/parallel.py` (`/parallel/import`, `/pull`, `/compare`)
- **What:** compares JB Elite One payroll against the current payroll tool, flagging net differences above `parallel_run.tolerance_minor` (100 = 1.00). Used from go-live until Full Transition ([runbook](../../runbook.md)).

## Account > My work (self-service)
- **Route:** `/account/work/*` (attendance, leave, overtime, payslips, expenses, requests, kpis); the old `/me/*` redirects. Account settings are at `/account/settings`.
- **Roles:** everyone.
- **Code:** `backend/app/modules/hr/me.py` (`/api/me`), `frontend/src/pages/account/` (`Account.jsx`, `MyWork.jsx`, `Settings.jsx`). The Me sheet (`components/layout/MeSheet.jsx`) sits behind every avatar.
- **What:** attendance with the clock card, leave, overtime, payslips (print or save as PDF, CSV), expenses, requests, My KPIs ([kpi-commissions.md](kpi-commissions.md)). Clock-in photo, location and the selfie check are described under Attendance and in [home feed](../help-center/home-feed.md).

## Rules (all PLACEHOLDER until confirmed)
`leave_policy`, `attendance_policy`, `payroll_config`, `hr_alerts`, `onboarding_template`, `admin_request_types`, `parallel_run`, `department_heads`, and the `leave`, `overtime`, `payroll`, `admin_request` chains.
