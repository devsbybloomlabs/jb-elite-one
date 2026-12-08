# P12 Manager.io-style Accounting area

JB Elite's accountants already work in [Manager.io](https://www.manager.io). P12 gives them the same screens and flows inside JB Elite One at `/accounting`, so moving off Manager needs no retraining. It is a new way into the same books: every posting still goes through `finance/ledger.post`, and Finance (`/finance`) keeps its analyst views (overview, budgets, segments, consolidation).

Delivers no new Annex B-1 IDs. It presents FIN-02, FIN-04, FIN-05 and FIN-06 in a familiar form and adds the Manager tabs the scope implies (receipts, payments, transfers, credit and debit notes, fixed assets).

## Sources
- The user's screenshots of Manager: business panel, Summary, Balance Sheet, Aged Receivables, P&L.
- Manager guides: sales invoices, sales invoice form, receipts, receipt form, summary view, reports, bank reconciliations, batch operations, settings.
- The live demo (demo.manager.cloud) is behind a paid subscription. A client ask for screenshots of JB Elite's own setup is in `docs/CLIENT-BLOCKERS.md`.

## Look (scoped to `.mgr`, `frontend/src/pages/accounting/manager.css`)
- **Page and panel:** gray page, white business panel, business name header.
- **Tab list:** a left list of tabs with icons, blue links and rounded count badges, plus a Customize link.
- **Content:** a gray strip with a faded title and plain bordered buttons.
- **Summary:** yellow-headed cards with a bold total and blue amounts that drill down.
- **Documents and reports:** rendered as paper sheets.
- This look knowingly breaks the P11 "no outlines" rule, inside this area only.

## Checklist
- [x] Shell: business panel, tab list with counts (`GET /api/accounting/tabs`), Customize (`PUT /api/accounting/tabs`, finance managers), company switcher
- [x] Summary: balance sheet and P&L cards for the financial year to date, period Edit (`GET /api/accounting/summary`)
- [x] Account drill-down with starting balance and running balance (`GET /api/accounting/accounts/{code}/transactions`)
- [x] Shared list, form and view building blocks: search, columns, status pills, totals, Edit links, paper view with Edit, Clone, Print, PDF, Email, Copy to
- [x] Sales Invoices (New posts on Create; due Immediate/Net/By; per-line account, discount, tax code), Customers, Suppliers and Purchase Invoices tabs
- [x] Receipts and Payments: standalone lists, multi-invoice allocation, oldest-first default, account lines; every payment still waits for the approval chain (AI-07), then Mark paid
- [x] Inter Account Transfers and Bank Reconciliations
- [ ] Credit Notes and Debit Notes
- [ ] Reports tab: Balance Sheet, P&L (columns per period), Trial Balance, Aged Receivables and Payables, General Ledger, Customer Statements, Cash Summary, with saved reports and Print, PDF, Email, Export
- [ ] Fixed Assets and Depreciation Entries
- [ ] Settings: tabs, tax codes, lock date; Journal Entries; Quotes, POs, Inventory, Employees, Payslips tabs over the existing modules
- [ ] Batch Operations: paste from a spreadsheet to create or update

## Placeholders and assumptions
- All bank accounts share ledger account 1010 (placeholder chart), so a reconciliation shows a book balance only when a company has one bank in its own currency; otherwise it reconciles by unmatched statement lines. Each bank gets its own ledger account once JB Elite's chart arrives.
- Transfers between currencies are not supported yet.
- Tax codes VAT (company rate), Zero rated, Exempt; customers in another country are zero rated.
- **Tabs:** Manager's tab order with every tab on, until JB Elite shows which tabs they use.
- **Summary period:** the company's financial year to date (`fiscal_year_start_month`). The balance sheet shows "Earnings to date" as its own equity line.
- **Not yet in Manager style:** tabs without a Manager-style screen still link to the existing screen for that record type.
