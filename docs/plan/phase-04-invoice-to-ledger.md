# P4 Invoice-to-Ledger

**Dates:** Dec 4–9  
**Exit:** Invoice → GL → statements automated with balanced ledger and consolidation

## Features

- [x] **FIN-01** Milestone invoicing (rule `billing_milestones`: handlers and kits 30% on PO acceptance / 70% on delivery, other items 100% on delivery; drafts raised on the trigger, issued by finance; PLACEHOLDER milestones until input 3)
- [x] **FIN-02** Receivables and payables (invoices with VAT/GST per company, receipts with realised FX, LOG-07 wires applied by invoice number, unapplied payments; payables from matched supplier invoices, payments through the `payment` approval chain; aging)
- [x] **FIN-03** Collections (nightly `collection_reminders`: AI-drafted reminders sent through the gateway, pause for disputes, promise-to-pay, escalation at 30 days)
- [x] **FIN-04** Bank reconciliation (statement lines matched to receipts, invoices or approved payments; exact booked matches applied on import; bank-only items posted or set aside)
- [x] **FIN-05** General ledger (immutable, balanced, idempotent entries per company; automatic postings from invoices, receipts, deliveries, goods receipts, supplier invoices and payments; manual journals through the `journal` approval chain; reversals; period close; nightly `trial_balance`; PLACEHOLDER chart of accounts until input 2)
- [x] **FIN-06** Financial statements (P&L with prior period, balance sheet, indirect cash flow, straight from the ledger)
- [x] **FIN-07** Budget against actual (budgets per account and department, CSV import, variance flags; spending patterns from 12 months of postings suggest next year's budget and flag unusual months)
- [x] **FIN-08** Segment reporting (company, department, product line, customer, supplier, country; PHP at average BSP rate)
- [x] **FIN-09** Consolidation (P&L at average BSP rates, balance sheet at closing rates, translation reserve, intercompany eliminated)
- [x] **INT-05** Banks (CSV, Excel and OFX statement import; bank API adapter interface with a mock feed; real API per bank waits for the bank's documentation)
- [x] **PLT-04** Multi-company and multi-country (books, currency, tax rate and chart of accounts per company; company-scoped access; consolidated reporting on top)
- [x] **AI-05** Financial Analyst (nightly `finance_analyst` flags overdue collections, budget variances and 13-week cash risk; model writes the summary and actions, figures come from the books)

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-11-29 | local dev (no deploy yet) | internal | P4 built on placeholder chart of accounts, rules and bank layout: 175 API and 116 E2E tests green (full E2E 4.4 min). Two P4 QA agents and a P0-P3 regression ran: no regressions; 29 P4 issues (major: AP over-scheduling and lost updates, a wire applied twice, bank matches above balance losing the excess, future/huge statement lines, cross-company set-aside, analyst run shown to the wrong scope, consolidated cash flow not eliminating intercompany, CEO able to reverse and close periods, spending patterns biased by empty months, unbudgeted spend not flagged). Re-verify confirmed all fixed and found concurrent settlements over-clearing the booked payable; fixed with a regression test |
