# Admin guide: Finance (sidebar "Finance")

Invoicing and collections, supplier payables, bank matching, the general ledger, financial statements and budgets.

Roles: the `finance` module is LEAD for Finance Manager, WORK for Accountant, CEO level for the CEO (read and approve only). Ledger control actions need both `edit` and `approve`, so only Finance Manager (and Super Admin) can run them.

How-to for users: [Finance guide](../help-center/finance.md).

## Overview
- **Route:** `/finance`.
- **Roles:** Finance Manager, Accountant, CEO.
- **Module:** `finance`
- **Code:** `backend/app/modules/finance/reports.py`, `analyst.py` (`/api/finance`), `frontend/src/pages/finance/Overview.jsx`
- **What:** cash, receivables and payables position, plus **AI financial analyst** flags (`finance_insights` action, thresholds in `finance_alerts`).
- **Automations:** `finance_analyst` (06:30) runs the nightly analysis; `finance_sync` (01:30) posts anything the hooks missed; `trial_balance` (01:45) checks for ledger drift.

## Receivables
- **Route:** `/finance/receivables`, invoice at `/finance/receivables/:id`.
- **Roles:** Finance Manager, Accountant.
- **Module:** `finance`
- **Code:** `backend/app/modules/finance/invoices.py`, `collections.py`
- **What:** customer invoices (from a delivery or milestone per `billing_milestones`, or manual), issue, void, hold, notes, receipts, unapplied payments, aging and collections.
- **Automations:** `collection_reminders` (08:00) sends payment reminders and escalates overdue invoices (rule `collection_reminders`; the `collection_reminder` AI action is auto).
- **Approvals:** customer payments received are posted through `finance/hooks.record_customer_payment`.

## Payables
- **Route:** `/finance/payables`, `/finance/payables/:id`.
- **Roles:** Finance Manager, Accountant.
- **Module:** `finance`
- **Code:** `invoices.py` (`/payables`, `/payables/{iid}/payments`, `/ap-payments/{pid}/paid`)
- **What:** supplier invoices matched in Purchasing ([purchasing.md](purchasing.md)); schedule a payment, then mark it paid.
- **Approvals:** a supplier `payment` approval by amount: up to 100,000 Finance Manager, above that CEO (placeholder). The AI never pays (`payment` is always human).

## Bank
- **Route:** `/finance/bank`.
- **Roles:** Finance Manager, Accountant.
- **Module:** `finance`
- **Code:** `backend/app/modules/finance/bank.py` (`/api/finance/bank`), adapters in `backend/app/integrations/banks/` (mock)
- **What:** import a statement, auto-match lines within `bank_match_tolerance`, match, unmatch, ignore or post a line, and read the reconciliation. The statement column layout is a placeholder until a real bank file arrives.

## Ledger
- **Route:** `/finance/ledger`.
- **Roles:** Finance Manager (control actions), Accountant (view, post).
- **Module:** `finance`
- **Code:** `backend/app/modules/finance/ledger.py`
- **What:** chart of accounts (placeholder), journals, trial balance, period close and reopen. Journal entries are immutable and balanced; corrections are reversals. Only past months can be closed.
- **Approvals:** a manual journal raises a `journal` approval: up to 250,000 Finance Manager, above that CEO. Journal adjustments by the AI are locked to a person.
> **Warning** Other modules never write journals directly. They go through `finance/hooks.py` and read the books through `finance/queries.py`. Do not add direct inserts.

## Statements
- **Route:** `/finance/statements`.
- **Roles:** Finance Manager, Accountant, CEO.
- **Module:** `finance`
- **Code:** `reports.py` (`/statements/pnl|balance-sheet|cash-flow`), `frontend/src/pages/finance/Statements.jsx`
- **What:** P&L, balance sheet, cash flow per company and period, with FX rate dates recorded.

## Budget and segments
- **Route:** `/finance/budget`.
- **Roles:** Finance Manager, Accountant.
- **Module:** `finance`
- **Code:** `reports.py` (`/budgets`, `/budget-vs-actual`, `/budget-suggestions`, `/segments`)
- **What:** budgets (import supported), budget against actual, AI suggestions to apply, and segment reporting.
> Seeded budgets sit below actuals, so most demo claims show over budget. Salaries are double counted in demo data (P4 opex seed and P5 payroll both hit account 6100).

## Rules (PLACEHOLDER until confirmed)
`billing_milestones`, `collection_reminders`, `bank_match_tolerance`, `finance_alerts`, and the `payment` and `journal` chains in `authority_matrix`.

## Resetting demo data
`cd backend && .venv/bin/python -m scripts.reset_finance` wipes finance data so it reseeds on the next start. Never run it on staging or production.
