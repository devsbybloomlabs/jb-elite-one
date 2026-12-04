# User guides (SUP-04)

Staff user guides for JB Elite One, one per area. They are task-oriented ("How to ..." steps, what each status means,
FAQ, who to ask) and are written for JB Elite staff, not developers.

**Where they live.** The guides are served inside the app by the Help center (sidebar **Help**, or **?** in the header):
browse, search, or "Ask how to..." and the assistant answers from the guides with links to the sections it used.
Emergent deploys only `backend/` and `frontend/`, so the source of truth is
[`backend/app/modules/help/guides/`](../../backend/app/modules/help/guides/) (screenshots in its `img/` folder).
This page is only an index; edit the guides there.

| Guide | What it covers | Main roles |
|---|---|---|
| [Getting Started](../../backend/app/modules/help/guides/getting-started.md) | How to sign in, set up multi-factor sign-in, find your way around, and handle notifications, approvals, AI reviews and exports. | super_admin, ceo, finance_manager, accountant, sales_manager, sales_rep, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, service_manager, service_engineer, hr_officer, staff |
| [Sales & CRM](../../backend/app/modules/help/guides/sales-crm.md) | How to manage customers and contacts, track deals in the pipeline, build and send quotations, get discount approvals and turn a customer PO into a sales order. | sales_manager, sales_rep, ceo, super_admin |
| [Field Sales](../../backend/app/modules/help/guides/field-sales.md) | How to plan and check in to customer visits, record meetings with consent, confirm AI minutes, and use the heat map, PO matching and targets. | sales_manager, sales_rep, ceo, super_admin |
| [Inventory](../../backend/app/modules/help/guides/inventory.md) | How to check stock by location, read free versus reserved stock, adjust and transfer stock, follow movements and act on reorder alerts. | purchasing_manager, purchasing_officer, sales_manager, sales_rep, logistics_manager, logistics_officer, service_manager, service_engineer, ceo, super_admin |
| [Purchasing](../../backend/app/modules/help/guides/purchasing.md) | How to raise and approve purchase requests, get supplier quotes, create and approve purchase orders, log supplier updates, receive goods, match supplier invoices and read supplier scorecards. | purchasing_manager, purchasing_officer, finance_manager, logistics_manager, ceo, super_admin |
| [Logistics](../../backend/app/modules/help/guides/logistics.md) | How to follow a customer order from PO to delivery, dispatch shipments, track carriers, upload proof of delivery and record customer payments. | logistics_manager, logistics_officer, sales_manager, sales_rep, purchasing_manager, finance_manager, ceo |
| [Inbox & Tasks](../../backend/app/modules/help/guides/inbox-and-tasks.md) | How the AI sorts incoming email and messages, routes them to the right person, drafts replies and quotations, and how you work your tasks. | sales_manager, sales_rep, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, service_manager, service_engineer, finance_manager, accountant, ceo |
| [Client Support](../../backend/app/modules/help/guides/client-support.md) | How the AI agent answers clients in Microsoft Teams, what it may do on its own, and how staff verify senders, take over chats, approve requests and keep the knowledge base. | sales_manager, sales_rep, logistics_manager, logistics_officer, service_manager, service_engineer, ceo |
| [Finance](../../backend/app/modules/help/guides/finance.md) | How to issue invoices, record customer receipts, chase collections, pay suppliers, match bank statements, post manual journals, close months and read the statements. | finance_manager, accountant, ceo |
| [Expenses](../../backend/app/modules/help/guides/expenses.md) | How to file an expense claim from a receipt photo, how the AI and budget checks work, how claims are approved and paid, and how cash advances, petty cash and liquidation work. | staff, sales_rep, sales_manager, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, service_manager, service_engineer, hr_officer, finance_manager, accountant, ceo |
| [HR & Payroll](../../backend/app/modules/help/guides/hr-payroll.md) | Employee records, attendance, leave and overtime, payroll runs and payslips, skills, recruitment, assets, the parallel run, and your own self-service under My HR. | hr_officer, finance_manager, ceo, super_admin, staff, sales_rep, sales_manager, service_engineer, service_manager, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, accountant |
| [KPI & Commissions](../../backend/app/modules/help/guides/kpi-commissions.md) | KPI dashboards, targets against actuals, the sales funnel, performance, commission runs from draft to payroll, worked and windfall deals, the incentive report and your own KPIs. | finance_manager, sales_manager, service_manager, hr_officer, ceo, super_admin, sales_rep, service_engineer, staff |
| [Service](../../backend/app/modules/help/guides/service.md) | Service tickets and SLA clocks, AI troubleshooting, dispatch, work orders with GPS check-in, after-work reports, preventive maintenance, service contracts, machine data and the engineer's My jobs. | service_manager, service_engineer, ceo, super_admin |
| [Intelligence](../../backend/app/modules/help/guides/intelligence.md) | The sales forecast and its scenarios, deal closing probability, shortfall actions that become tasks, cross-sell, competitors, comparison sheets, markets, target accounts and AI research briefs with sources. | sales_manager, sales_rep, ceo, service_manager, purchasing_manager, super_admin |
| [CEO Dashboard](../../backend/app/modules/help/guides/ceo-dashboard.md) | The CEO view of bookings, revenue, gross profit and cash against target and forecast, the filters, operations and performance panels, the daily digest, Ask the AI with cited answers, and management report downloads. | ceo, finance_manager, sales_manager, super_admin |
| [Marketing](../../backend/app/modules/help/guides/marketing.md) | Using BloomEngage and BloomConnect inside JB Elite, working the leads queue, website inquiries and watching usage credits. | sales_manager, sales_rep, ceo |
| [Customer Portal](../../backend/app/modules/help/guides/customer-portal.md) | How customers use the JB Elite customer portal, and how JB Elite staff give, manage and remove a customer's portal access. | sales_manager, sales_rep, service_manager, ceo |
| [Mobile App](../../backend/app/modules/help/guides/mobile-app.md) | Using the JB Elite One phone app in the field: sign in, visits and check-in, service jobs and reports, working offline, location sharing and alerts. | sales_rep, sales_manager, service_engineer, service_manager |

Also:

- [Super admin guide](../admin-guide.md): users and roles, rules engine and PLACEHOLDER rules, feature flags, jobs, audit.
- [Training plan](../training-plan.md): sessions per department, train-the-trainer, materials and schedule around go-live.

## Editing a guide

1. Edit the markdown file in `backend/app/modules/help/guides/`. Keep the front matter (`title`, `summary`, `roles`).
2. Use `## ` for each task or topic and `### ` for FAQ questions. Each heading is one searchable section and its anchor
   (lowercase, words joined by `-`) is what search results and AI answers link to, so keep headings unique and
   self-explanatory ("How to approve a leave request").
3. Screenshots go in `img/` as JPEG, 1280x800, under ~150 KB, referenced as `![caption](img/name.jpg)`.
4. Restart the backend (guides are read once at start-up) and run `tests/test_help.py`.
