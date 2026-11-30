# P6 Service & Field Engineering

**Dates:** Dec 9–12  
**Exit:** Ticket → dispatch → work order → after-work report → digest

## Features

- [x] **SVC-01** Ticketing
- [x] **SVC-02** AI troubleshooting
- [x] **SVC-03** Engineer dispatch
- [x] **SVC-04** Engineer heat map and availability
- [x] **SVC-05** Work orders and scheduling
- [x] **SVC-06** After-work reports
- [x] **SVC-07** Repair KPIs
- [x] **SVC-08** SLA monitoring
- [x] **SVC-09** Preventive maintenance
- [x] **SVC-10** Contract renewals
- [x] **SVC-11** Parts quotation before PM
- [x] **AI-03** Technical Support Assistant
- [x] **CSX-05** Technical queries

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-11-30 | local dev (no deploy yet) | internal | P6 built on placeholder rules (SLA hours, PM intervals and kits, renewal stages, dispatch weights, model-to-skill map): 326 API and 201 E2E tests green (full E2E 12.7 min). Exit flow through the UI in `p6-flow.spec.js` (ticket, AI suggestions, dispatch, GPS check-in, after-work report, next PM date, CEO dashboard digest). QA: one P6 agent + three P0-P5 regression agents found ~30 issues (major: Teams agent sent order and general questions to the new technical-query tool, reviewed technical answers never reached the client, early contract renewal dropped cover, cancelled tickets kept live work orders, KPI-06 and service metrics counted different tickets, visit and territory pickers capped at 500 customers, ledger accepted unparseable dates, PM quotes for paused or moved visits still sent). All fixed with regression tests; a re-verify confirmed 24 of 27 and the 6 follow-ups it found are fixed. Dev data: 700+ test customers and leftover journals dated "garbage"/2099 from a pre-fix P5 probe remain in the dev DB (reset_finance + reset_p5 clean them) |
