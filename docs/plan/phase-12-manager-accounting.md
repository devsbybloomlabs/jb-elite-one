# P12 Manager.io structure in Finance

JB Elite's accountants already work in [Manager.io](https://www.manager.io). P12 gives Finance Manager's structure and flows (its tab list, Summary, list, form and document screens, receipts and payments allocation, reports) so moving off Manager needs no retraining. Every posting still goes through `finance/ledger.post`.

**Lesson (2026-12-08).** The first cut was a separate `/accounting` area that also copied Manager's look (light gray panel, bordered buttons, yellow cards). Inside the dark app it read as an embed and was rejected. It was merged into Finance in the JB Elite design the same day; `/accounting/*` now redirects. Copy a familiar tool's structure and flows, never its chrome.

Delivers no new Annex B-1 IDs. It presents FIN-02, FIN-04, FIN-05 and FIN-06 in a familiar form and adds the Manager tabs the scope implies (receipts, payments, transfers, credit and debit notes, fixed assets).

## Sources
- The user's screenshots of Manager: business panel, Summary, Balance Sheet, Aged Receivables, P&L.
- Manager guides: sales invoices, sales invoice form, receipts, receipt form, summary view, reports, bank reconciliations, batch operations, settings.
- The live demo (demo.manager.cloud) is behind a paid subscription. A client ask for screenshots of JB Elite's own setup is in `docs/CLIENT-BLOCKERS.md`.

## Look and structure
- The JB Elite design with the P11 taste rules: `bg-ink-800` panels with tone steps, no outlines or resting shadows, one accent (`jb`), the app's own `Input`, `Select`, `Button`, `Badge` and `DataTable`.
- `pages/finance/Finance.jsx` is the shell. A grouped side list (`FINANCE_NAV` in `pages/finance/kit.jsx`) carries counts from `GET /api/accounting/tabs` and the business in focus (stored per browser). On a phone it becomes one scrolling row.
- Groups: Overview (Summary, Insights), Cash (bank and cash accounts, receipts, payments, transfers, bank reconciliations), Sales (customers, sales invoices), Purchases (suppliers, purchase invoices), Books (journal entries), Reports (reports index, financial statements, budget and segments), Settings (tabs, chart of accounts, periods). Sales quotes, purchase orders, inventory, employees and payslips stay in their own modules.
- Documents (invoice, receipt) show as a white printable page (`PaperSheet`, `document.css` prints only the page).
- Old paths redirect: `receivables` to `sales-invoices`, `payables` to `purchase-invoices`, `ledger` to `journal-entries`, `bank` to `bank-reconciliations`, `/accounting/*` to `/finance/*`. The API stays under `/api/accounting` (`backend/app/modules/finance/manager.py`).

## Checklist
- [x] Shell: grouped side list with counts (`GET /api/accounting/tabs`), which tabs show per company in Settings (`PUT /api/accounting/tabs`, finance managers), business switcher
- [x] Summary: headline figures, balance sheet and P&L groups for the financial year to date, Period, what needs doing (`GET /api/accounting/summary`)
- [x] Account drill-down with starting balance and running balance (`GET /api/accounting/accounts/{code}/transactions`)
- [x] Shared pieces: `DataTable` totals and hidden columns, due badges, `PaperSheet`, invoice view with Clone, Print or PDF, Email
- [x] Sales Invoices (New posts on Create; due Immediate/Net/By; per-line account, discount, tax code), Customers, Suppliers and Purchase Invoices tabs
- [x] Receipts and Payments: standalone lists, multi-invoice allocation, oldest-first default, account lines; every payment still waits for the approval chain (AI-07), then Mark paid
- [x] Inter Account Transfers and Bank Reconciliations
- [ ] Credit Notes and Debit Notes
- [ ] Report documents: Balance Sheet and P&L with a column per period, Customer Statements, Cash Summary as printable pages, saved report settings
- [ ] Fixed Assets and Depreciation Entries
- [x] Journal entries (journal, adjustments, trial balance), Reports index, Settings (tabs, chart of accounts, periods)
- [ ] Settings: tax codes, lock date
- [ ] Batch Operations: paste from a spreadsheet to create or update

## Placeholders and assumptions
- All bank accounts share ledger account 1010 (placeholder chart), so a reconciliation shows a book balance only when a company has one bank in its own currency; otherwise it reconciles by unmatched statement lines. Each bank gets its own ledger account once JB Elite's chart arrives.
- Transfers between currencies are not supported yet.
- Tax codes VAT (company rate), Zero rated, Exempt; customers in another country are zero rated.
- **Tabs:** Manager's tab order with every tab on, until JB Elite shows which tabs they use.
- **Summary period:** the company's financial year to date (`fiscal_year_start_month`). The balance sheet shows "Earnings to date" as its own equity line.
- **Not built yet:** Credit notes, Debit notes and Fixed assets join the side list when they land.
