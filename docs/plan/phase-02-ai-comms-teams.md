# P2 AI Comms + Teams agent (sandbox)

**Dates:** Dec 1–5  
**Exit:** Email→categorize→draft quote and Teams agent loop working on the Bloom M365 dev tenant; Feasibility Report drafted

## Features

- [ ] **COM-01** Outlook and Teams (Graph) ⛔ _production needs client M365 admin consent (input 4)_ (built on mock adapters; Graph mail/Teams adapters written in `integrations/m365/graph.py`, unproven until dev-tenant creds)
- [x] **COM-02** Email reading and sorting (email poll job every 5 min + inbox; mock provider until ANTHROPIC_API_KEY)
- [x] **COM-03** RFQ to draft quotation (all-SKU RFQs from known contacts draft automatically; anything uncertain goes to review)
- [x] **COM-04** AI-drafted replies (drafts are sent by a person; complaints and price/discount/commitment wording need a manager)
- [x] **COM-05** Task assignment (rule `comms_routing`, PLACEHOLDER; account owner first, then least-loaded person in the role)
- [x] **COM-06** Escalation
- [ ] **COM-07** Messaging channels ⛔ _Viber/WeChat business API accounts from client_ (mock channels feed the same inbox; real WhatsApp/Viber/WeChat need the client's business accounts)
- [x] **COM-08** Supplier email tracking (supplier can only move its own POs; same path as manual 'Log supplier update')
- [ ] **TMS-01** Feasibility test + report ⛔ _final test on client tenant (input 4)_ (draft in `docs/feasibility-report.md`; live test waits for dev-tenant creds, final test for input 4)
- [x] **TMS-02** Message intake
- [x] **TMS-03** Client matching
- [x] **TMS-04** Context and knowledge isolation
- [x] **TMS-05** Platform actions
- [x] **TMS-06** Automation Matrix (rule `support_matrix`, PLACEHOLDER)
- [ ] **TMS-07** Replies in Teams ⛔ _reply route agreed in writing after feasibility_ (replies post through the mock Teams adapter; Graph route raises until A/B is chosen)
- [x] **TMS-08** Verified completion
- [x] **TMS-09** Human takeover
- [x] **TMS-10** Support inbox
- [x] **TMS-11** Audit and response times (180 s target, rule `support_sla_seconds`)
- [x] **TMS-12** Safeguards
- [x] **CSX-06** Suppliers by email
- [x] **AI-01** Sales Assistant (draft quotations, replies and follow-ups; visit summaries and next-best actions come with P3 field sales)
- [x] **AI-02** Customer Service Agent (email triage + Teams agent; tickets are a minimal `tickets` collection until the P6 service desk)
- [ ] **INT-01** Microsoft 365 (see COM-01)
- [ ] **INT-02** Messaging platforms (see COM-07)

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-11-29 | local dev (no deploy yet) | internal | P2 built on mock M365 and mock AI: 112 API tests and 72 E2E tests green; qa-tester found 18 issues (1 blocker, 8 major), all fixed with regression tests and re-verified (4 small follow-ups also fixed); exit flow (email to draft quote, Teams agent loop, takeover) runs in the UI |
