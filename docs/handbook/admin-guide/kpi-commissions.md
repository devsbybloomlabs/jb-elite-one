# Admin guide: KPI & Commissions (sidebar "KPI & Commissions")

KPI dashboards and targets, the sales funnel, performance review, monthly commission runs and the incentive report.

Roles: the `kpi` module is LEAD for Finance Manager, VIEW for Sales Manager, Service Manager and HR Officer, CEO level for the CEO. Everyone can see their own KPIs under Account > My work (`/account/work/kpis`, `GET /api/kpi/me`). Service Manager reads engineer KPIs scoped to Service.

How-to for users: [KPI & Commissions guide](../help-center/kpi-commissions.md).

## Dashboard
- **Route:** `/kpi`.
- **Roles:** Finance Manager, Sales, Service Managers, HR Officer, CEO.
- **Module:** `kpi`
- **Code:** `backend/app/modules/kpi/router.py` (`/api/kpi/dashboard`, `/meta`), `metrics.py`, `frontend/src/pages/kpi/Dashboard.jsx`
- **What:** department and company dashboards (`kpi/router.department_dashboard`). Non-sales targets come from `kpi_targets` (attendance rate, lateness, task completion, visits, win rate, engineer tickets, response and resolution).

## People
- **Route:** `/kpi/people`, person at `/kpi/people/:id`.
- **Roles:** same as Dashboard, scoped to the viewer's department where applicable.
- **Module:** `kpi`
- **Code:** `router.py` (`/people`, `/people/{uid}`), `frontend/src/pages/kpi/People.jsx`
- **What:** one person's KPIs against target.

## Targets
- **Route:** `/kpi/targets`.
- **Roles:** same as Dashboard.
- **Module:** `kpi`
- **Code:** `router.py` (`GET /targets`), `frontend/src/pages/kpi/Targets.jsx`
- **What:** per-rep PO value against `sales_targets`, split into worked and windfall deals ([field-sales.md](field-sales.md)).

## Funnel
- **Route:** `/kpi/funnel`.
- **Roles:** same as Dashboard.
- **Module:** `kpi`
- **Code:** `router.py` (`GET /funnel`), `frontend/src/pages/kpi/Funnel.jsx`
- **What:** conversion from lead through RFQ and quote to PO, based on the pipeline stages ([sales.md](sales.md)) (unconfirmed).

## Commissions
- **Route:** `/kpi/commissions`, run at `/kpi/commissions/:id`.
- **Roles:** Finance Manager (create, edit, submit); Sales Manager views.
- **Module:** `kpi`
- **Code:** `backend/app/modules/kpi/commissions.py` (`/api/kpi/commissions`), `frontend/src/pages/kpi/Commissions.jsx`
- **What:** a monthly run per company: one line per rep, computed from worked and windfall deals, `commission_plan` (default 2.0% rate, windfall multiplier 0.5) and `commission_policy` (basis `po_value` or `collected`, per-category rates, optional attainment accelerator). Adjustments can be added or removed; **recompute** refreshes from current data.
- **Workflow:** open or review the draft, add adjustments, **submit**, wait for approval, then the amounts flow to payroll through `hr/inputs.py` ([hr-payroll.md](hr-payroll.md)) and the books through `finance/hooks.py`. A run with a negative line or nothing to pay cannot be submitted.
- **Automations:** `kpi_commission_draft` (02:15) keeps a draft run for the current month in every company (recomputes it, or opens one when new deals wait).
- **Approvals:** `commission` chain on the run total: up to 200,000 Finance Manager, above that CEO. Segregation of duties: the submitter is skipped from their own tier only when nobody else holds it (`skip_own_role="sole"`), so a second Finance Manager decides, otherwise the CEO.

## Performance
- **Route:** `/kpi/performance`.
- **Roles:** same as Dashboard.
- **Module:** `kpi`
- **Code:** `router.py` (`GET /performance`), `frontend/src/pages/kpi/Performance.jsx`
- **What:** performance review across people and departments (exact layout unconfirmed, see the Help Center page).

## Incentive report
- **Route:** `/kpi/incentives`.
- **Roles:** same as Dashboard; export needs `kpi` export.
- **Module:** `kpi`
- **Code:** `router.py` (`/incentives`, `/incentives/export`), `frontend/src/pages/kpi/Incentives.jsx`
- **What:** printable and exportable incentive statement per person and period.

## Rules (all PLACEHOLDER until confirmed)
`commission_plan`, `commission_policy`, `kpi_targets`, `sales_targets`, `department_heads`, and the `commission` chain ([system.md](system.md#authority-matrix)).
> **Warning** Commission rates and the windfall multiplier decide real pay. Confirm them with JB Elite and save as confirmed before the first live run.
