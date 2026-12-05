# Admin guide: Field Sales (sidebar "Field Sales")

Customer visits with GPS check-in and AI minutes, the territory heat map, visit-to-PO matching and rep targets.

Roles: the `field` module is LEAD for Sales Manager, WORK for Sales Representative, CEO level for the CEO. Reps see only their own visits.

How-to for users: [Field Sales guide](../help-center/field-sales.md), [mobile app guide](../help-center/mobile-app.md).

## Visits
- **Route:** `/field`, detail at `/field/visits/:id`.
- **Roles:** Sales Manager (all reps), Sales Representative (own visits), CEO (view).
- **Module:** `field`
- **Code:** `backend/app/modules/field/visits.py` (`/api/field`), `frontend/src/pages/field/Visits.jsx`, `VisitDetail.jsx`, `AtSite.jsx`
- **What:** planned and walk-in visits, check-in with photo and GPS, meeting recording (with consent), AI minutes the rep confirms, check-out or cancel. Recordings go through `app/ai/transcribe.py`, which is a mock until a provider is chosen (`TRANSCRIBE_PROVIDER`).
- **Workflow:** plan, check in on site, record, review and confirm minutes, check out. Confirmed minutes become tasks and opportunities (`pipeline.new_opportunity`).
- **Automations:** `visit_reminders` (every 5 minutes) pushes reminders before planned visits to the phone app. Competitor equipment mentioned in notes is recorded by `competitor_visit_sweep` (19:15), see [intelligence.md](intelligence.md).
- **Rules:** `visit_checkin_radius_m` (default 500 m): a check-in farther from the customer's map pin is flagged, not blocked. A customer with no pin shows "pin set" instead of a distance.

## Heat map
- **Route:** `/field/map`.
- **Roles:** Sales Manager, Sales Representative, CEO.
- **Module:** `field`
- **Code:** `backend/app/modules/field/insights.py` (`GET /api/field/map`, territories), `frontend/src/pages/field/FieldMap.jsx`, `components/MapView.jsx`
- **What:** accounts coloured by visit coverage and worked POs, with missed-opportunity flags (top customer or open quote without a recent visit, equipment due without an opportunity, lapsed orders) from the `missed_opportunity_rules` rule.
- **Workflow:** Sales Managers create and edit territories (needs `field` approve: `POST/PATCH/DELETE /territories`). Territory membership is exclusive, assigning a customer moves it.
> Map tiles come from tile.openstreetmap.org, which is for dev and demo only. Set `REACT_APP_MAP_TILES_URL` to a licensed provider for production.

## PO matching
- **Route:** `/field/matching`.
- **Roles:** Sales Manager (run and override), Sales Representative (view).
- **Module:** `field` (`approve` for run and override)
- **Code:** `backend/app/modules/field/matching.py`, `frontend/src/pages/field/Matching.jsx`
- **What:** classifies every customer PO as **worked** (a visit or forecast for that customer within `visit_match_window_days`, default 90) or **windfall**. Worked deals earn the full commission rate, windfall deals get the windfall multiplier from `commission_plan` ([kpi-commissions.md](kpi-commissions.md)).
- **Workflow:** review, then override a classification with a reason (audited).
- **Automations:** `deal_matching` (02:30) re-runs the matching.

## Targets
- **Route:** `/field/targets`.
- **Roles:** Sales Manager, Sales Representative, CEO.
- **Module:** `field`
- **Code:** `backend/app/modules/field/insights.py` (`GET /targets`), `frontend/src/pages/field/Targets.jsx`
- **What:** monthly target per rep against actual PO value, with a commission forecast. Targets live in `sales_targets` (monthly per rep, `by_user` overrides).

## Rules (all PLACEHOLDER until confirmed)
`visit_checkin_radius_m`, `visit_match_window_days`, `missed_opportunity_rules`, `sales_targets`, `commission_plan`. Edit in Super Admin > Rules & approvals ([system.md](system.md)).

## Phone data
Location pings and push tokens come from the phone app and are governed by consent and the `location_tracking` and `mobile_push` rules, see [system.md](system.md#devices-and-location-consent).
