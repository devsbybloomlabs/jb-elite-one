# P5 Expenses, HR/Payroll, KPI & Commissions

**Dates:** Dec 7–11  
**Exit:** Expense → approval → payroll → GL, and commissions computed from the rules engine

## Features

- [x] **EXP-01** Receipt capture (OCR)
- [x] **EXP-02** AI receipt validation
- [x] **EXP-03** Cash advance and petty cash
- [x] **EXP-04** Budget check
- [x] **EXP-05** Approval routing
- [x] **EXP-06** Reimbursement to payroll
- [x] **EXP-07** Liquidation deadline
- [x] **EXP-09** Rulebook setup ⛔ _Rulebook (input 3)_
- [x] **HR-01** Employee records
- [x] **HR-02** Attendance, leave and overtime
- [x] **HR-03** Configurable payroll ⛔ _TH/SG statutory values confirmed in discovery (Sec. 7.2)_
- [x] **HR-04** Payroll sync
- [x] **HR-05** Training and skills
- [x] **HR-06** Recruitment and onboarding
- [x] **HR-07** Assets and admin requests
- [x] **HR-08** Employee self-service
- [x] **KPI-01** KPI dashboards
- [x] **KPI-02** Targets against actuals
- [x] **KPI-03** Sales funnel metrics
- [x] **KPI-04** Commission calculation ⛔ _commission rates (input 3)_
- [x] **KPI-05** Worked and windfall deals
- [x] **KPI-06** Engineer and employee performance
- [x] **KPI-07** Incentive reports
- [x] **INT-06** Current accounting and payroll tools ⛔ _access to current accounting/payroll tools_

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-11-29 | local dev (no deploy yet) | internal | P5 built on placeholder rules (statutory tables, commission policy, expense rulebook): 256 API and 178 E2E tests green (full E2E 8.3 min; P0 MFA TOTP test flaked once, passed on rerun). Exit flow through the UI in `p5-flow.spec.js`. QA: two P5 agents + P0-P4 regression found 30+ issues (major: concurrent approvals/releases/returns/submits/payroll runs moving money more than once, payroll inputs counted twice, managers stuck on their own approval step, free-standing approvals bindable to real documents, stale responses in the shared data hook). Fixer agents closed all with regression tests; a re-verify confirmed them and found 7 more (duplicate approval chains on parallel submit, unvalidated payroll paid date, old advance release dates, self-edit of bank details), all fixed |
