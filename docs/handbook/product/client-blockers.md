# Client blockers

What Bloom DevLabs still needs from JB Elite (or from Bloom's own accounts) and what each item unblocks. Source: `docs/CLIENT-BLOCKERS.md`.

Under Schedule B section 6, JB Elite provides inputs 1 to 8 by Nov 24, 2026. Under section 7.1, a delay moves the affected milestones by the same number of days. Record the date each input actually arrives, because it is the evidence if dates shift.

We build everything before the input arrives. Arrival then means entering config, swapping credentials or running an import. The team never stops work for a missing input: it assumes a default or a PLACEHOLDER (rule flagged `placeholder: True`, or a mock adapter) and logs it here.

> **Warning** Every default in the "Placeholder default today" column is an assumption made by Bloom, not a JB Elite decision `(unconfirmed)`. Do not quote them to the client as agreed values.

All rows below were `Pending` on 2026-12-05. None has a recorded arrival date.

## Numbered inputs (Schedule B section 6)

| # | Input needed from JB Elite | What it unblocks | Placeholder default today | Status |
| --- | --- | --- | --- | --- |
| 1 | Access to current platforms and interface screenshots | Matching labels and flows to what staff already know (UI polish, all modules) | Bloom's own wireframes and flows `(unconfirmed)` | Pending |
| 2 | Data exports: customers, contacts, installed equipment, suppliers, inventory, price lists, open quotes, POs, sales history, financial and employee data | PLT-10, INT-03, FIN-05 (chart of accounts), PLT-04 (tax rates), SAL-04 (prices) | Excel import templates in `templates/import/`, importer with validation report, synthetic dataset in the same shape `(unconfirmed)` | Pending |
| 3 | Rulebook ("blue book"): commission rates, delivery lead times, billing milestones, scorecard criteria, expense liquidation rules, approval limits | Removing the PLACEHOLDER flag on about seventy rules (see rule groups below) | Seeded sensible values in the rules engine and authority matrix `(unconfirmed)` | Pending |
| 4 | Microsoft 365 logins and admin consent, plus a technical contact and sample data per existing system | COM-01, TMS-01, TMS-07, INT-01, INT-03, INT-06 | Whole flow runs on mock M365 adapters; Graph adapter written but unproven; Feasibility Report draft in `docs/feasibility-report.md` `(unconfirmed)` | Pending |
| 5 | Website content, logos, brand assets, domain and DNS access | WEB-03, WEB-04, WEB-05 | Site built with placeholder copy in `website/content/*.ts`; logo already in `assets/` `(unconfirmed)` | Pending (logo received) |
| 6 | Sample machine data and export formats per equipment model | MAI-01, INT-08 | One invented CSV layout per seeded model (TH-5800, TH-3200, TH-9100) and an invented alarm catalogue `(unconfirmed)` | Pending |
| 7 | AI model provider account under JB Elite billing | AI-10, AI-11 | Deterministic mock AI; Claude adapter ready for a key `(unconfirmed)` | Pending |
| 8 | Executive sponsor and a process champion per department | COM-06, AI-09, EXP-05 (named escalation targets) | Escalation by role, not by person. Sponsor named (J. Briones Jr.), champions pending | Partly received |

## Other inputs

| Input needed | What it unblocks | Placeholder default today | Status |
| --- | --- | --- | --- |
| Bank and courier details (Schedule B section 7.4) | INT-05, FIN-04, INT-07 | Statement import with a guessed column layout; mock bank feed; guessed carrier list (LBC, 2GO, DHL, FedEx, Kerry) `(unconfirmed)` | Pending |
| WhatsApp Business, Viber and WeChat business accounts | COM-07, INT-02, MKT-02 | Mock channel adapter feeding the same inbox as email `(unconfirmed)` | Pending |
| Maps provider and licence, and the place-name (geocoding) provider | INT-04, SAL-07, SAL-11, SVC-04 | OpenStreetMap tiles and Nominatim place names, both for demos only, not for production traffic. Choose Google or Mapbox for go-live; clock-in coordinates go to the provider chosen `(unconfirmed)` | Pending |
| BIR details (TIN, RDO, registered address, signatory) and the accountant's check of the eight form layouts | P14C, P15D | Forms filled from payroll and the books on the official layouts; company details and rates are placeholders `(unconfirmed)` | Pending |
| AI provider accounts (Anthropic, OpenAI, OpenCode, OpenRouter), spend limits and routing | P14E, AI-01, AI-10 | Built-in mock; the `ai_routing` rule is a placeholder; keys are pasted in Control Room > Integrations `(unconfirmed)` | Pending |
| Web push keys (VAPID) and which events may push | P18B | Off until keys are generated in Integrations; shift-start reminder is a placeholder `(unconfirmed)` | Pending |
| Selfie check at clock-in: on or off, who reviews, privacy wording | P18C | Rule `clockin_face_check` is a placeholder; mock check unless a vision key is set; never blocks a clock-in `(unconfirmed)` | Pending |
| Speech-to-text provider for visit recordings | SAL-08 | Mock transcript; audio stored with a consent flag `(unconfirmed)` | Pending |
| Payroll statutory values per country (Schedule B section 7.2) and access to the current payroll or accounting tool | HR-03, HR-04, INT-06 | PH, TH, SG and US placeholder tables in the `payroll_config` rule; mock payroll tool; parallel run from a CSV register `(unconfirmed)` | Pending |
| Service terms: SLA table, contract templates and pricing, PM intervals and parts kits per model, engineer skills per model | SVC-03, SVC-08 to SVC-11, AI-03 | Placeholder rules and seeded synthetic contracts, schedules and manuals `(unconfirmed)` | Pending |
| Competitor and market data, and any licensed feed JB Elite approves (Schedule B section 7.5, at its own cost) | CMI-01 to CMI-07, AI-04, INT-09 | Seeded synthetic competitors and a mock public-news feed `(unconfirmed)` | Pending |
| Courier and freight accounts (carrier names, API access or the sender address of carrier emails) | INT-07 | Mock tracker and carrier email parsing on the mock AI `(unconfirmed)` | Pending |
| Customer portal setup: approved email domains per customer, who is purchasing, management, engineer or portal admin, the portal web address | CSX-01 to CSX-05 | `portal_visibility` and `portal_access` placeholder rules; free-mail domains never approved `(unconfirmed)` | Pending |
| BloomEngage and BloomConnect workspace for JB Elite (Bloom side): API key, webhook secret, live embed addresses, starting credits, reload price, licence wording | MKT-01 to MKT-06 | Mock Bloom adapter; placeholder `bloom_credits` (60,000 starting credits for 6 months, 10,000-credit reload) `(unconfirmed)` | Pending (Bloom side) |
| Signed Annex B-1 review (Confirmed, Change or Remove per line) | Any change or removal to phase checklists | Phase checklists in `docs/plan/` as drafted | Pending (was due Nov 24) |
| Mobile apps: app name and icon, store listings, push credentials, background-location policy | MOB-01, MOB-02, MOB-04, MOB-06, MOB-07 | Placeholder bundle id `com.bloomdevlabs.jbelite`; placeholder `mobile_push` and `location_tracking` rules `(unconfirmed)` | Pending |

## Rule groups waiting on input 3

These rules are seeded as PLACEHOLDER. Each is confirmed in Super Admin, Rules & approvals, with a reason for the audit trail (see the [admin guide](../admin-guide/README.md)).

| Area | Rules and the default assumed `(unconfirmed)` |
| --- | --- |
| Approvals | `authority_matrix` chains for expenses, purchases, payments, discounts, journals, advances, payroll, commissions, leave, overtime, admin requests; reminder after 24 h, escalate to the CEO after 48 h |
| Expenses | `expense_policy`, `expense_routing` (President signs every claim last), `expense_budgets`, `liquidation_rules` (month end, cutoff day 3, payroll deduction), `petty_cash_rules` |
| Sales and commission | `commission_policy` (basis PO value, no category rates), `commission_plan` (2%, windfall x0.5), `kpi_targets`, quote discount limits, check-in radius, visit-to-PO match window |
| HR | `leave_policy`, `attendance_policy` (08:30 start, 10 min grace), `onboarding_template`, `admin_request_types`, `payroll_config` |
| Service | `service_sla` (hours per priority, premium contracts x0.5), `pm_policy` (90-day interval), `pm_parts_kits`, `contract_renewal` (60, 30, 7 days), `dispatch_policy` (skill 45, distance 30, load 25; max 5 open jobs), `repair_policy`, check-in radius 500 m |
| Intelligence | `forecast_policy` (stage probabilities 10, 30 and 60 percent; history model after 60 closed deals), `delay_buffer_policy`, `supplier_flag_policy`, `scorecard_criteria`, `part_lifecycle`, `machine_thresholds`, `cross_sell_policy`, `market_feed`, `management_reports`, `ceo_targets` |
| Customers | `portal_visibility`, `portal_access` (72 h invites, 12 h sessions), `website_inquiry` (10 per IP and 5 per email per hour), `bloom_credits`, `bloom_sync` |
| Mobile | `mobile_push`, `location_tracking` (field roles only, after consent, only while clocked in, one point a minute, kept 30 days) |

## Go-live items that depend on accounts

From `docs/runbook.md` section 9: M365 admin consent, messaging accounts, current-system access and exports, the speech provider, the BSP rate feed confirmation, website content and domain, JB Elite's AI provider account, store accounts and listing approval, and the placeholder rulebook. Also open in `docs/security.md`: confirm Emergent-managed MongoDB encrypts at rest (or move production to Atlas) and engage the external penetration tester on staging.

See also the [product overview](overview.md) and the [decision log](decisions.md), where each default is recorded with status Default (unconfirmed).
