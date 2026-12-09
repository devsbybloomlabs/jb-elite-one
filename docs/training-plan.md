# Training plan (SUP-04)

User training for JB Elite One, delivered by Bloom DevLabs before and around go-live (**Dec 21, 2026**). Every session is
hands-on on **staging** with synthetic data, and uses the in-app **Help** center (sidebar "Help" or the "?" in the
header) as the handout: the same guides staff will search and "Ask how to..." after go-live.

Dates, names and rooms are PLACEHOLDERs until JB Elite confirms attendees and availability (see
[CLIENT-BLOCKERS](CLIENT-BLOCKERS.md)).

## Approach

- **Role-based, short sessions.** 60 to 120 minutes per department, max 10 people, one laptop each. Recorded (Teams) for
  people who miss it and for new hires.
- **Do, not watch.** Each session is 30% demo and 70% exercises on staging, signed in with the trainee's own staging
  account (MFA set up in the first ten minutes).
- **Process champions.** One champion per department is trained first (train-the-trainer), co-hosts their team's
  session and becomes the first line of support after go-live.
- **Guides first.** Every exercise ends with "find this in Help": trainees search or ask the assistant, so they learn
  where answers live instead of memorising screens.
- **Feedback loop.** Questions that the guides did not answer are logged in each session and fixed in the guides
  before go-live.

## Prerequisites (all sessions)

| Item | Owner | Due |
|---|---|---|
| Staging accounts for every trainee (role, company, department) | JB Elite HR + Bloom | Dec 9 |
| Authenticator app on each trainee's phone (Microsoft or Google Authenticator) | Trainee | Before session |
| Staging seeded with synthetic data; demo logins switched off | Bloom | Dec 9 |
| Laptop with Chrome or Edge; phone with the field app (field roles) | Trainee | Before session |
| Champion named per department | JB Elite management | Dec 8 |

## Train-the-trainer (process champions)

| | |
|---|---|
| **Audience** | One champion per department (Sales, Field Sales, Purchasing and Inventory, Logistics, Finance, HR, Service, Marketing) plus the internal super admin |
| **Duration** | 2 x 3 hours |
| **Agenda** | Day 1: end-to-end tour of the flows (RFQ to delivery, invoice to ledger, expense to payroll, ticket to report); the Help center and how to update a guide request; approvals and AI review queue; who handles what. Day 2: each champion runs their own department's exercise set while the others play trainees; common errors and how to triage them (data issue, permission, bug); escalation to Bloom support. |
| **Exercises** | Run your department's full exercise list below without help; answer five "how do I" questions using only Help; raise a test support request. |
| **Output** | Champion sign-off checklist; list of open questions fed into the guides |

## Sessions by department and role

| Session | Audience (roles) | Duration | Guides |
|---|---|---|---|
| 1. Getting started (everyone, can be combined with the first department session) | All staff | 45 min | getting-started |
| 2. Sales and CRM | sales_rep, sales_manager | 2 h | sales-crm, inbox-and-tasks, intelligence |
| 3. Field sales and mobile app | sales_rep, sales_manager | 1.5 h | field-sales, mobile-app |
| 4. Purchasing and inventory | purchasing_manager, purchasing_officer | 2 h | purchasing, inventory |
| 5. Logistics | logistics_manager, logistics_officer | 1.5 h | logistics |
| 6. Finance | finance_manager, accountant | 2 x 2 h | finance, expenses |
| 7. HR, payroll and KPI | hr_officer, finance_manager | 2 h | hr-payroll, kpi-commissions |
| 8. Expenses and self-service (everyone) | All staff | 45 min | expenses, hr-payroll (Account > My work) |
| 9. Service and field engineering | service_manager, service_engineer | 2 h | service, mobile-app, client-support |
| 10. Marketing and customer portal | sales_manager, marketing users, account owners | 1.5 h | marketing, customer-portal |
| 11. CEO and management view | ceo, department heads | 1 h (1:1) | ceo-dashboard, intelligence |
| 12. Super admin | JB Elite internal admin | 2 h | docs/admin-guide.md |

### 1. Getting started
- **Agenda:** sign in and MFA; the sidebar and what each role sees; notifications; approvals; exports; Account > My work; Help center
  and Ask how to.
- **Exercises:** set up MFA; open a notification and follow its link; approve or reject a test request with a reason;
  export a list to Excel; ask Help "how do I set up MFA?" and open the cited section.

### 2. Sales and CRM
- **Agenda:** customers and contacts; pipeline stages; quotations with stock reservation and discount approvals;
  customer PO to sales order; emails triaged by the AI into tasks and draft quotations; forecast and cross-sell.
- **Exercises:** create an opportunity; build a quotation with one discounted line and see it go to approval; record a
  customer PO; take an RFQ email from the inbox to a draft quotation; send a reviewed AI reply draft.

### 3. Field sales and mobile app
- **Agenda:** planning visits; check-in with photo and GPS; recording with customer consent; AI minutes and confirming
  follow-ups; offline use; location sharing consent.
- **Exercises (on the phone, outdoors if possible):** plan and check in to a visit; record a short mock meeting; confirm
  the minutes into an opportunity and tasks; switch to airplane mode, file notes, reconnect and watch them sync.

### 4. Purchasing and inventory
- **Agenda:** stock, reserved and free; reorder alerts; purchase requests and orders with approvals; supplier RFQs and
  award; receiving goods; supplier updates from email; lead times and scorecards.
- **Exercises:** raise a PO from a reorder alert; approve it as manager; receive a partial delivery; record the
  supplier invoice; adjust and transfer stock with a reason.

### 5. Logistics
- **Agenda:** sales orders waiting on stock; dispatch; shipments and courier tracking; proof of delivery; delay risk.
- **Exercises:** dispatch an order; add a tracking number; upload a proof of delivery; find late orders.

### 6. Finance (two sessions)
- **Agenda part 1:** invoices from billing milestones; issuing; receivables and collection reminders; recording customer
  receipts; payables and supplier invoice matching; payment approvals.
- **Agenda part 2:** bank statement import and matching; manual journals (approval, reversal, never edit); closing a
  period; statements, budgets, consolidation; the AI analyst.
- **Exercises:** issue an invoice; record a receipt against it; import a sample bank statement and match lines; post
  and reverse a manual journal; run the P&L for last month.

### 7. HR, payroll and KPI
- **Agenda:** employees and org; attendance; leave and overtime approvals; payroll runs (placeholder statutory tables,
  parallel run against the current tool); payslips; skills and certifications; recruitment; commission runs and
  incentives.
- **Exercises:** approve a leave request; run a draft payroll and compare it in the parallel run; release payslips;
  draft and submit a commission run.

### 8. Expenses and self-service (everyone)
- **Agenda:** filing a claim from a receipt photo; why a claim goes to finance (AI unsure or over budget); cash advances
  and liquidation cutoffs; Account > My work (leave, overtime, payslips, requests, KPIs).
- **Exercises:** file a claim from a photo; request a cash advance; file a leave request; download a payslip.

### 9. Service and field engineering
- **Agenda:** tickets and SLA clocks; AI troubleshooting suggestions; dispatch ranking and override reasons; work orders
  with GPS check-in; after-work reports; PM schedules and parts quotes; contracts; machine log uploads; Teams agent
  takeover.
- **Exercises:** triage a ticket; dispatch it; as the engineer, check in and file the after-work report on the phone;
  upload a sample machine log and read the diagnosis; take over a Teams conversation.

### 10. Marketing and customer portal
- **Agenda:** BloomEngage and BloomConnect in the Marketing tab; leads queue (attach, convert, discard); website
  inquiries; credits; approving a customer's email domains and access requests; what customers see.
- **Exercises:** convert a lead; attach a "possible match" to a customer; approve a portal domain and invite a test
  customer user; sign in to the portal as that user and raise a ticket.

### 11. CEO and management view
- **Agenda:** headline numbers against target and forecast; filters; the daily digest; Ask the AI and its citations;
  management report exports.
- **Exercises:** ask three real questions and open their sources; export one report.

### 12. Super admin
- **Agenda:** users and roles; rules engine and the PLACEHOLDER rules to confirm before go-live; authority matrix and
  automation matrix; feature flags; jobs; audit log; AI usage; imports.
- **Exercises:** invite and deactivate a user; reset MFA; change a rule value with a reason and find it in the audit
  log; hide and show a module tab.

## Materials

- In-app **Help** center: one guide per area (source: `backend/app/modules/help/guides/`, index in
  [user-guide/README.md](user-guide/README.md)), searchable and answerable by the assistant.
- [Super admin guide](admin-guide.md).
- Exercise sheets per session (one page each, generated from the exercise lists above).
- Session recordings (Teams), stored in a JB Elite SharePoint folder (PLACEHOLDER location).
- Staging URL and the trainee account list (sent by Bloom; never shared in a group chat).
- Quick-reference card: sign in and MFA, where Help is, who the champions are, how to reach support.
- Champion sign-off checklist and the feedback log.

## Schedule (PLACEHOLDER, to confirm with JB Elite)

| Date | Session |
|---|---|
| Mon Dec 14 | Train-the-trainer day 1 |
| Tue Dec 15 | Train-the-trainer day 2; super admin |
| Wed Dec 16 | Getting started (all, two slots); Sales and CRM; Field sales and mobile app |
| Thu Dec 17 | Finance part 1; Purchasing and inventory; Logistics |
| Fri Dec 18 | Finance part 2; HR, payroll and KPI; Service and field engineering |
| Sat Dec 19 | Expenses and self-service (all, two slots); Marketing and customer portal; CEO 1:1 |
| Sun Dec 20 | Make-up sessions; guide fixes from the feedback log |
| **Mon Dec 21** | **Go-live.** Champions and Bloom on floor support (hypercare) |
| Dec 22 to Jan 8 | Daily 15-minute stand-up with champions; refresher sessions on request; new-hire onboarding uses the recordings |

## Success measures

- Every trainee has signed in to staging with MFA before go-live.
- Each department's champion completed the sign-off checklist.
- Each trainee completed their session's exercises (tracked on the attendance sheet).
- Support requests in the first two weeks that the guides already answer are pointed to the guide section; the rest
  become guide updates.
