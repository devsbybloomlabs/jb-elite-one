# Development phases

Source: `JB_Elite_Final_Scope_of_Work - For Angelo.pdf` (Schedule B, Schedule E, Annex B-1). Phases are vertical business-flow slices; each ends demoable on Emergent staging. Every Annex B-1 feature ID appears in exactly one phase.

Legend: `[ ]` todo · `[x]` done · ⛔ = can be built now, but finishing it needs a client input (see [CLIENT-BLOCKERS](../CLIENT-BLOCKERS.md)).

| Phase | Dates | Exit criterion | IDs |
|---|---|---|---|
| [P0 Foundation](phase-00-foundation.md) | Nov 25–27 | Platform shell with auth+MFA, RBAC, super admin, audit, notifications, rules engine, FX, export, seed + importer running on Emergent staging | 16 |
| [P1 RFQ-to-Delivery](phase-01-rfq-to-delivery.md) | Nov 27–Dec 3 | RFQ → quotation → PO → delivery runs end to end on synthetic data | 26 |
| [P2 AI Comms + Teams agent (sandbox)](phase-02-ai-comms-teams.md) | Dec 1–5 | Email→categorize→draft quote and Teams agent loop working on the Bloom M365 dev tenant; Feasibility Report drafted | 25 |
| [P3 Field Sales](phase-03-field-sales.md) | Dec 3–6 | Visit check-in → recording → minutes → action items → PO matching visible on heat map | 7 |
| [P4 Invoice-to-Ledger](phase-04-invoice-to-ledger.md) | Dec 4–9 | Invoice → GL → statements automated with balanced ledger and consolidation | 12 |
| [P5 Expenses, HR/Payroll, KPI & Commissions](phase-05-expenses-hr-kpi.md) | Dec 7–11 | Expense → approval → payroll → GL, and commissions computed from the rules engine | 24 |
| [P6 Service & Field Engineering](phase-06-service.md) | Dec 9–12 | Ticket → dispatch → work order → after-work report → digest | 13 |
| [P7 Intelligence + full CEO view](phase-07-intelligence-ceo.md) | Dec 11–16 | Forecasts, machine AI framework, competitor intel, full CEO dashboard, daily digest and Ask the AI with citations | 37 |
| [P8a Customer Portal + Marketing](phase-08a-portal-marketing.md) | Dec 5–8 | Portal with email-domain access + role visibility; Connect/Engage embedded with CRM sync (contract Phase 1 scope) | 10 |
| [P8b Website](phase-08b-website.md) | Dec 12–16 | Public website on staging with placeholder content, RFQ form to CRM, portal link | 5 |
| [P9 Mobile (Expo)](phase-09-mobile.md) | Dec 5–18 | iOS/Android builds on TestFlight / Play internal with field features, push, offline and background GPS | 6 |
| [P10 Hardening & handover prep](phase-10-hardening.md) | Dec 16–20 | Load, security, backup/restore verified; docs, training and store submission done; go-live runbook | 5 |
| [P13 Unified spec (SquadZip, Manager.io, Sprout)](phase-13-unified-spec.md) | Dec 8-12 | SquadZip polish, location and geofences, Manager.io books depth, Sprout PH statutory outputs, privacy | 0 new (parity items) |
| [P14 Polish, integrations hub, multi-provider AI, tour](phase-14-polish-integrations-ai.md) | Dec 9-12 | Light-mode depth, info popups, own names, clock in/out, in-app maps, BIR forms in Finance, integrations hub, AI routing + agent tools, tour | 0 new (client requests) |
| [P15 BugSmash fixes, mobile shell, SquadZip mobile feed, BIR on paper (with P16: search everything, integrations hub v2)](phase-15-mobile-bugsmash-bir.md) | Dec 9 | Account card, installable phone app with bottom bar, dense mobile feed, BIR forms on official layouts, search over every page, keys pasted in the app | 0 new (client review) |
| [P17 Mobile feel, clock-in everywhere, My Space](phase-17-mobile-feel.md) | Dec 9 | Attached phone top bar, swipe-to-dismiss sheets, clock-in with location help, Bloom buttons in the Deal Room | 0 new (client review) |
| [P18 Delight and trust](phase-18-delight.md) | Dec 9 | Swipe to approve with Undo, pull to refresh, live updates, web push, morning brief, selfie check, clean demo database | 0 new (client review) |
| [P19 One Me, calmer sheets, phone-first Home](phase-19-one-me.md) | Dec 9 | One Me sheet, Account with My work and Settings, partial-height Search and JB AI sheets, Simplified Command Deck by default | 0 new (client review) |
| [P20 Offline first for the field day](phase-20-offline-first.md) | Dec 9-10 | Clock in and out, posts, comments, tasks, visits, work order reports and expense claims work with no connection and keep the time they were done | 0 new (client request) |
| [P21 Role-first screens](P21-role-first-screens.md) | Dec 10 | Each role lands on its own day screen; lead studio; Command Deck slides; People Hub overview; effects, arrival and polish | 0 new (client review) |
| [P22 Find in feed, Confirm it's you to clock](phase-22-find-and-confirm.md) | Dec 10 | Type "anything about /Customer from %last week" to filter Home; clocking in and out needs a passkey or the password | 0 new (client request) |
| [P23 The SOP day (JBE-ADM-008)](phase-23-sop-day.md) | Dec 12 | The app follows JB Elite's Squadzip process: itinerary, clock in with a stamped selfie, tasks with requirements, templates, pipeline updates, stories with ziptags, end-of-day check and clock-out selfie; managers' Day check | 0 new (client SOP) |
| [P24 Audit fixes](phase-24-audit-fixes.md) | Dec 13 | Security, user-flow and UI/UX audit findings fixed in phases: confirms and portal session, high-severity security, sessions and tokens, hardening, flows, UI consistency | 0 new (hardening) |
| [P11 Familiar UI (Squadzip reference)](phase-11-familiar-ui.md) | Dec 7–18 | Staff land on a Squadzip-style Home and feed (clock-in, itinerary, stories, ziptags, reports) on web and mobile | 0 new (delivers SAL/HR/KPI/MOB IDs in familiar form) |
| [P12 Manager.io-style Accounting](phase-12-manager-accounting.md) | Dec 8– | Accountants work in an `/accounting` area that copies Manager.io's tabs, Summary, documents and reports | 0 new (FIN-02/04/05/06 in familiar form) |

## Status (2026-12-06; P14 to P19 added 2026-12-09, see their plan pages)

All phases P0 to P10 are built and QA-tested locally: 559 API tests and 351 Playwright tests (350 passed, 1 skipped)
across the staff app, customer portal, public website and the mobile web build. Every unticked ID left is waiting on a
client input or an account, never on build work (⛔ items, see [CLIENT-BLOCKERS](../CLIENT-BLOCKERS.md)):
M365 consent (COM-01, TMS-01, TMS-07, INT-01), messaging business accounts (COM-07, INT-02), current-system data and
access (PLT-10, INT-03), the speech-to-text provider (SAL-08), the BSP rate feed (PLT-05), website content and domain
(WEB-03, WEB-04), store accounts (MOB-02, MOB-07) and the AI provider account in JB Elite's name (AI-10). Nothing is
deployed yet; the steps are in [the runbook](../runbook.md).

## Tracking

Nifty card **BLO1-12 "JB Elite One"** (Bloom Labs Production Line, lane *In Development – Gelo*) is the tracker. Each slice above is a "feature IDs" checklist on the contract-phase subtask it delivers; tick items in both places as features land.

| Contract phase (Nifty subtask) | Dev slices |
|---|---|
| BLO1-16 Discovery and design | P0 |
| BLO1-17 Phase 1: Priority automation (due Dec 6) | P1, P2, P3, P8a |
| BLO1-18 Finance, Service and People (due Dec 13) | P4, P5, P6 |
| BLO1-19 Intelligence (due Dec 20) | P7, P8b, P9 |
| BLO1-20 Testing, hardening and handover | P10 |
| BLO1-15 Client inputs | see [CLIENT-BLOCKERS](../CLIENT-BLOCKERS.md) |

## After go-live (not build phases)

- **SUP-01** Support hours
- **SUP-02** Response and resolution
- **SUP-03** Warranty
- **SUP-05** Parallel testing
- **SUP-06** Minor adjustments
- **SUP-07** Maintenance

## Out of scope (change order)

- Voice-command CRM interaction
- Patent consultation and filings
