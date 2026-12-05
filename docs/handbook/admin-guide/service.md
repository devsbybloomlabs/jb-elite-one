# Admin guide: Service (sidebar "Service")

Service tickets with SLA clocks, AI troubleshooting, dispatch, work orders with GPS check-in, after-work reports, preventive maintenance, contracts and machine data.

Roles: the `service` module is LEAD for Service Manager, WORK for Field Service Engineer, CEO level for the CEO. Managers (Service Manager, Super Admin, CEO, `MANAGER_ROLES` in `service/common.py`) see everything; engineers see only their own jobs and a reduced tab set (My jobs, Tickets, Work orders, Assistant).

How-to for users: [Service guide](../help-center/service.md), [mobile app guide](../help-center/mobile-app.md) for engineers in the field.

## Tickets
- **Route:** `/service` (managers) or `/service/tickets`, detail at `/service/tickets/:id`.
- **Roles:** Service Manager, Field Service Engineer (own jobs), CEO (view).
- **Module:** `service`
- **Code:** `backend/app/modules/service/tickets.py`, `ai.py`, `sla.py` (`/api/service`), `frontend/src/pages/service/Tickets.jsx`, `TicketDetail.jsx`
- **What:** tickets from staff, the customer portal ([customer-portal.md](customer-portal.md)) and the Teams agent ([client-support.md](client-support.md)). They reuse `db.tickets`, the same records KPI reads. AI triage and troubleshooting suggestions appear on each ticket; possible false urgency is flagged for a person.
- **Automations:** `service_sla_check` (every 15 minutes) warns when `warn_at_pct` (75) of the response or resolution window is used and flags breaches.
- **Rules:** `service_sla` (hours by priority: response 24/8/4/2, resolution 120/72/48/24; premium contract tier halves the windows), `repair_policy`.

## Dispatch and map
- **Route:** `/service/map`.
- **Roles:** Service Manager (engineers are redirected to My jobs).
- **Module:** `service`
- **Code:** `backend/app/modules/service/dispatch.py` (`/tickets/{tid}/dispatch`, `/assign`, `/map`, `/schedule`, `/engineers`), `frontend/src/pages/service/DispatchMap.jsx`
- **What:** ranks engineers by skill, distance and workload (`dispatch_policy`: weights 0.45, 0.30, 0.25; max 5 open jobs; max 300 km) and assigns. Assignment needs `service` approve. Engineers share location through the phone app ([system.md](system.md#devices-and-location-consent)).

## Work orders
- **Route:** `/service/work-orders`, detail at `/service/work-orders/:id`, engineers' queue at `/service/my`.
- **Roles:** Service Manager, Field Service Engineer.
- **Module:** `service`
- **Code:** `workorders.py`, `reports.py`, `engineers.py`, `frontend/src/pages/service/WorkOrders.jsx`, `MyJobs.jsx`
- **What:** en route, GPS check-in (within `service_checkin_radius_m`, default 500 m), after-work report with photos, cancel. Reports feed the CEO digest via `reports.digest_items(day)` ([ceo-dashboard.md](ceo-dashboard.md)).

## PM and contracts
- **Route:** `/service/pm`.
- **Roles:** Service Manager.
- **Module:** `service`
- **Code:** `backend/app/modules/service/pm.py`, `contracts.py`, `frontend/src/pages/service/PmContracts.jsx`
- **What:** preventive maintenance schedule per machine and service contracts (create, renew, cancel).
- **Automations:** `service_pm_schedule` (06:30) sends PM reminders (14 and 3 days before), opens PM work orders 14 days ahead and prepares parts quotations 21 days ahead. `service_contract_renewals` (07:00) flags contracts 60, 30 and 7 days before they end and expires ended ones.
- **Approvals:** a PM parts quotation goes through the `pm_parts_quote` chain (up to 250,000 Service Manager, above that Sales Manager) when `pm_parts_quote_mode` is `staff_approval` (default). It is created through `sales/quotations.create_draft` ([sales.md](sales.md)).

## Metrics
- **Route:** `/service/metrics`.
- **Roles:** Service Manager.
- **Module:** `service`
- **Code:** `backend/app/modules/service/metrics.py`, `frontend/src/pages/service/Metrics.jsx`
- **What:** response and resolution times, SLA breaches, repeat failures, engineer workload.

## Machines
- **Route:** `/service/machines`, detail at `/service/machines/:serial`.
- **Roles:** Service Manager, Field Service Engineer.
- **Module:** `service`
- **Code:** `backend/app/modules/service/machine_ai.py` (`/api/service/machines`), parsers in `backend/app/integrations/machines/`, `frontend/src/pages/service/Machines.jsx`, `MachineDetail.jsx`
- **What:** upload machine export data, view analysis, remote diagnosis, failure prediction and recommendations; fleet risk feeds [Intelligence](intelligence.md). Wear-part life uses `part_lifecycle`, alert levels `machine_thresholds`. Diagnosis is the `machine_diagnosis` AI action.

## Assistant
- **Route:** `/service/assistant`.
- **Roles:** Service Manager, Field Service Engineer.
- **Module:** `service`
- **Code:** `POST /api/service/ai/assist`, `frontend/src/pages/service/Assistant.jsx`
- **What:** AI help for troubleshooting with cited sources.

## Rules (all PLACEHOLDER until confirmed)
`service_sla`, `pm_policy`, `pm_parts_kits`, `pm_parts_quote_mode`, `contract_renewal`, `dispatch_policy`, `repair_policy`, `service_checkin_radius_m`, `machine_thresholds`, `part_lifecycle`. Edit in [system.md](system.md#rules-engine).
> Dispatch test runs create throwaway `svc-eng-*@jbelite.demo` engineers (deactivated afterwards); ignore them in user lists.
