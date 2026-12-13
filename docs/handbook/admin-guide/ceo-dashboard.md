# Admin guide: CEO Dashboard (sidebar "CEO Dashboard")

The executive view of bookings, revenue, gross profit and cash against target and forecast, the daily digest, Ask the AI with cited answers, and management report downloads.

Roles: the `dashboard` module is CEO level for the CEO, DASH (view, export) for Finance Manager and Sales Manager. Super Admin can open it too.

How-to for users: [CEO Dashboard guide](../help-center/ceo-dashboard.md).

## CEO view
- **Route:** `/dashboard`.
- **Roles:** CEO, Finance Manager, Sales Manager, Super Admin.
- **Module:** `dashboard`
- **Code:** `backend/app/modules/dashboard/ceo.py` (`GET /api/dashboard/ceo`, `/ceo/options`), `common.py`, `frontend/src/pages/Dashboard.jsx`, `frontend/src/pages/dashboard/deckParts.jsx`
- **What:** headline numbers with filters (company, product line, supplier), an operations panel, a performance panel and a live "today" section. Targets come from `ceo_targets`, `sales_targets` and the forecast seam `intel/forecast.forecast_totals` ([intelligence.md](intelligence.md)). Cash alerts use `finance_alerts` ([finance.md](finance.md)).
- **Rules:** `ceo_targets`, `forecast_policy`, `finance_alerts`, `sales_targets` (PLACEHOLDER; a `ceo_targets` rule, when present, overrides the defaults in `dashboard/common.py`).

## Daily digest
- **Route:** `/dashboard` (Digest panel), `GET /api/dashboard/digest`.
- **Roles:** same as CEO view.
- **Module:** `dashboard`
- **Code:** `backend/app/modules/dashboard/digest.py`, `frontend/src/pages/dashboard/Digest.jsx`
- **What:** visit reports and after-work reports of the day (`service/reports.digest_items(day)` is the seam), with counts.
- **Automations:** `ceo_daily_digest` runs at 19:00 company time.

## Ask the AI
- **Route:** `/dashboard` (Ask panel), `POST /api/dashboard/ask`.
- **Roles:** same as CEO view.
- **Module:** `dashboard`
- **Code:** `backend/app/modules/dashboard/advisor.py`, `frontend/src/pages/dashboard/AskPanel.jsx`
- **What:** natural-language questions answered from real records, each answer with `sources` links. Action `management_advice` is auto and routes to the CEO when confidence is low.
> Answers come from the mock AI unless `AI_PROVIDER=claude` and `ANTHROPIC_API_KEY` are set (see [system.md](system.md#ai-settings-and-usage)). The mock is a keyword matcher, not analysis.

## Management reports
- **Route:** `/dashboard` (Reports), `GET /api/dashboard/reports` and `/reports/{key}`.
- **Roles:** CEO, Finance Manager, Sales Manager (needs `dashboard` export).
- **Module:** `dashboard` (`export`)
- **Code:** `backend/app/modules/dashboard/reports.py`, `frontend/src/pages/dashboard/Reports.jsx`
- **What:** standard reports as Excel, CSV or on-screen preview. The list comes from the `management_reports` rule (PLACEHOLDER), so you can add or hide reports there.

## Related
- The CEO also holds the final step in most approval chains ([system.md](system.md#approvals)); the Approvals inbox is at `/approvals`.
- Support response-time figures may appear in the operations panel (unconfirmed).
