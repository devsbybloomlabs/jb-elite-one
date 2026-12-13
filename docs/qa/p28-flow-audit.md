# P28 user flow audit (FLOW4)

Date: 2026-12-14. Branch `p23-sop-day`, working tree as found. Method: code read of the older modules end to end, plus
role-by-role API probes against http://localhost:8001 (demo logins: admin, ceo, finance, salesmgr, rep.ph, purchasing,
logistics, service, fse.ph, accountant, hr, qa, buyer, shipping) comparing every Today figure, Command Deck tile and
notification link with the list it opens. A headless UI walk of all routes was started and abandoned (the CRA dev build
compiles each lazy chunk too slowly on this machine); no UI finding here depends on it. Earlier audits (P11, P24, P25, P27)
were read first; nothing below repeats a fixed item.

Scope covered: RFQ to quote to PO to delivery to invoice to receipt to journal; expense, advance, leave, overtime, payroll
and commission lifecycles; service ticket to work order to report to PM and the portal view of it; field, itinerary and Day
check; every approval kind (decider, handler, withdraw); Today and Command Deck tile counts against their lists;
notification targets; marketing leads; tasks.

Not tested: writes of any business record (the audit created no rows; the only side effects are sign-in sessions for the
demo users and two refused `POST /approvals/{id}/decide` calls, 403 and 404, on `apr_6010cafc94bfa239`); live Connect,
Microsoft or bank adapters; the browser UI of the findings (read from code and from the API responses the pages use).

Severity: high = a feature the plan marks done does not do its job or a flow cannot finish; medium = a role gets stuck or
misled; low = rough edge.

## Summary, ranked

| ID | Sev | One line |
|---|---|---|
| FLOW4-1 | high | Approvals whose step role has no holder in the document's company wait forever, and the CEO escalation cannot decide them |
| FLOW4-2 | high | Parts a service engineer uses on a report never leave stock and never reach an invoice |
| FLOW4-3 | medium | Approver notifications ignore company scope: other companies' approvals ping the wrong head and the link is a 404 |
| FLOW4-4 | medium | Treasury receipts never reach the Logistics order: "Paid" stays empty and a wire can be entered twice |
| FLOW4-5 | medium | Overtime and unpaid leave approved after the cycle's payroll run are silently never paid or deducted |
| FLOW4-6 | medium | A partly received PO cannot be closed short or cancelled, so it counts as open forever |
| FLOW4-7 | medium | A customer PO sent from the portal does not stop the quote expiring, is not on Today, and an expired quote cannot be reopened |
| FLOW4-8 | medium | A rejected quote can be edited (notes, terms, contact) but stays rejected, so it can be neither resubmitted nor sent |
| FLOW4-9 | medium | No withdraw or cancel for cash advances, supplier payments and journal requests, though claims, leave, POs and quotes have one |
| FLOW4-10 | medium | Finance manager's "Overdue sales invoices 67" opens one business (61) |
| FLOW4-11 | low | PO list "late" badge reads a field only set at receipt, so open late POs show none |
| FLOW4-12 | low | A dispatch cannot be corrected or reversed; the order waits on a proof of delivery for goods that never went |
| FLOW4-13 | low | A rejected commission run is terminal while a rejected payroll run can be resubmitted |
| FLOW4-14 | low | Portal customer cannot reply to or reopen a resolved ticket; the new ticket loses the reopen and first-time-fix link |
| FLOW4-15 | low | A lead stuck in converting or attaching is invisible and has no way back |
| FLOW4-16 | low | Customers made from leads keep `prospect: true` forever and nothing reads it |
| FLOW4-17 | low | Sales order status `closed` is read in eight places and never set |
| FLOW4-18 | low | The Management department is not a department head, so the CEO office's leave and claims go to the finance manager |
| FLOW4-19 | low | Status machines with no way out: in-progress ticket cannot be cancelled, done or abandoned task cannot be reopened |
| FLOW4-R1 | redundancy | Expenses > Approvals re-implements the Sign-off Desk queue |
| FLOW4-R2 | redundancy | Open and done status lists for sales orders and POs are copied in about ten places |
| FLOW4-R3 | redundancy | Two customer payment records (`payments`, `receipts`) with two meanings of "paid" |
| FLOW4-R4 | redundancy | Three ways to cancel an approval, only one audited |
| FLOW4-R5 | redundancy | Payroll reads leave and overtime by date window but everything else through inputs |

## High

### FLOW4-1 (high) Approvals with no reachable decider
Role: any requester in JBE-TH or JBE-SG; CEO; sales manager.
Steps: as `rep.th@` file an expense (or leave, discount quote, advance). The chain is `dept_manager` resolved through the
`department_heads` rule to `sales_manager`; the only sales manager is `salesmgr@`, whose scope is JBE-PH.
Expected: someone can decide it, or the escalation reaches someone who can.
Actual: live data has 26 pending expense approvals (25 JBE-TH, 1 JBE-SG, e.g. `apr_6010cafc94bfa239`) whose current step no
active person can decide. `salesmgr` gets 404 on it (`decide` and `GET` are company-scoped), the CEO gets 403 "This step needs a
sales manager" (`can_decide` and `decide` accept only the step's role or super admin), and the 48 hour escalation
(`sweep`) notifies the CEO "Overdue approval" for something the CEO cannot act on. Only a super admin can clear it. The same
holds for any step whose role is held only in another company, and for a department-head role with no holder at all.
Where: `backend/app/core/approvals.py:103-120` (`waiting_on`, `can_decide`), `:140-150` (`decide`), `:175-200` (`sweep`),
`backend/app/rules/authority.py:119-126` (`chain`).
Fix: let the escalation role (CEO) decide any pending step (record "decided as escalation"), and make `chain` or
`request` fall through to the next tier when no active holder of the role covers the document's company (log it on the
approval). Add a Command Deck or Sign-off Desk "No approver" count so it is seen before the 48 hours.

### FLOW4-2 (high) Service report parts do not move stock or bill
Role: service engineer, service manager, accountant.
Steps: file a report on a work order with Parts used (for example 2 x a stocked SKU).
Expected: the parts leave inventory and the work is billable (or at least the parts show on a draft invoice for Treasury).
Actual: `_parts` only checks that the SKU exists; the report stores `parts_used` and nothing else reads it except the machine
history and AI summaries. No call to `inventory/stock.py` (the only legal stock path) and no invoice, so stock on hand stays
too high, reorder alerts never fire for service parts, and the customer is never charged for parts. Repairs under a
service contract also never consume the PM parts reservation made by the PM quote.
Where: `backend/app/modules/service/reports.py:95-106,160,183`; compare `logistics/router.py:262-267`
(`stock.consume`) and `finance/invoices.py` manual invoices.
Fix: on filing, consume the parts through `stock.consume`/`stock.move("issue", ...)` against the engineer's location (or the
PM reservation), post cost of parts through `finance/hooks.py`, and put the parts on a draft invoice unless the contract
covers them. Warn when stock is short instead of failing the report.

## Medium

### FLOW4-3 (medium) Notifications by role ignore the company
Role: sales manager (and every role used in `notify(roles=...)`).
Steps: a JBE-TH rep submits an expense; as `salesmgr` open the bell.
Actual: "Approval needed: P24 scope check" arrives (12 such in the test account) and its link
`/approvals/apr_445f3da283ebe287` is a 404 because approvals are company-scoped. Title, requester and reason (and amounts in
the body) of other companies' documents also reach heads who may not read them. `resolve()` matches `role_ids` only.
Where: `backend/app/core/notifications.py:30-45`; callers in `core/approvals.py:91,168,187,193`,
`logistics/orders.py:115`, `purchasing/service.py:67`.
Fix: add an optional `company_id` to `notify`; keep recipients whose `company_ids` contain it or `*`. Pass it from
`approvals.request`, `decide`, `sweep` and the module callers.

### FLOW4-4 (medium) Treasury receipts are invisible to Logistics
Role: logistics officer, finance accountant.
Steps: Treasury > Receipts, record a customer's payment against the order's invoice. Open the order in Logistics.
Expected: Paid milestone done, paid amount shown.
Actual: the Logistics order's `paid_minor`, its "Paid" milestone and `/logistics/payments` are computed from `db.payments`,
which only the LOG-07 form writes. Receipts created in Treasury (`accounting/receipts`, multi-invoice) write `db.receipts`
only, so an invoice can be paid in full while the order says Paid: not done. The reverse hazard: the same wire logged in both
places posts two receipts (the LOG-07 hook applies it to the invoice too). Example: first order in the list shows
`paid_minor 0` with milestones `[true, false, false, false, false]`.
Where: `backend/app/modules/logistics/router.py:95-123,369-410`, `finance/hooks.py:44-60`,
`finance/invoices.py:310-350`.
Fix: one definition of paid per order: derive it from the order's invoices (`balance_minor`) or from `receipts` by `so_id`,
and make the LOG-07 form reject a wire already applied. Show Treasury receipts in the order's payments list.

### FLOW4-5 (medium) Late overtime and unpaid leave never reach payroll
Role: HR officer, employee.
Steps: overtime or unpaid leave for a cycle is approved after that cycle's run was approved or paid.
Expected: it is paid or deducted in the next run, as expenses, commissions and advances are.
Actual: payroll reads leave and overtime from the request tables by date window at compute time (`start..end` of the run's
cycle) and never marks them used. Anything approved after the run for those dates is not in any run: no input row, no held
warning, no "missed" list. Approved requests later cancelled by HR after payment do not reverse either.
Where: `backend/app/modules/hr/payroll.py:229-240`; contrast `hr/inputs.py` (catch-up by `period <=`).
Fix: queue approved overtime and unpaid-leave days as payroll inputs (`adjustment` kind, source `overtime_request`) when
approved, with the period of the work date, so a later run picks them up and `held` shows the rest. At least list approved
requests inside a paid cycle on the People Hub overview.

### FLOW4-6 (medium) No close-short for a partly received PO
Role: purchasing manager.
Steps: receive part of a PO, the supplier confirms the rest will never come.
Expected: close the PO short (or cancel the remainder).
Actual: `cancel_po` allows only draft, pending approval, approved and sent. A `partially_received` PO stays in `PO_OPEN`
forever: it counts in the open-PO tile and Command Deck, is flagged late forever, and its request cannot be re-ordered
(the request goes back to approved only on cancel). The customer order waiting on the missing lines cannot be reallocated.
Where: `backend/app/modules/purchasing/router.py:515-533`, `receiving.py:44-80`, `purchasing/service.py:16`.
Fix: a "Close short" action (approve level, reason) that sets status `received` with `closed_short`, releases the unfilled
quantity back to its purchase request, and notifies logistics.

### FLOW4-7 (medium) A portal PO does not protect its quote
Role: sales rep, customer.
Steps: a customer presses "Send PO" on a sent quote from the portal on the last valid day.
Expected: the rep sees it as work to do and the quote stays alive until they record it.
Actual: the only trace is one notification to the quote's owner. Today (rep and manager) lists nothing for it, the Quotations
list has no "PO received" filter, and the nightly job closes the quote as `expired` regardless of `portal_po`
(`valid_until < today`). `reopen` accepts only `lost`, so an expired quote with a customer PO on it cannot go back; the rep
must re-quote and re-reserve stock.
Where: `backend/app/modules/portal/views.py:156-176`, `sales/quotations.py:354-377` (reopen), `:428-431` (expiry),
`today/sections/sales.py:58-70`.
Fix: skip expiry while `portal_po` is set (or extend validity and notify), add a needs-you item "Customer PO waiting for
you" and a list filter, and let `reopen` take `expired`.

### FLOW4-8 (medium) Rejected quote cannot be resubmitted by editing its text
Role: sales rep.
Steps: the approver rejects a discount ("add the delivery terms"). Edit the quote's notes or terms, then Request approval.
Actual: only changing `lines` resets the status to draft (`update_quote`); notes, terms and contact edits keep `rejected`.
`request-approval` then answers "The approver rejected these terms; edit the quotation first" and `send` is blocked by the
approval requirement, so the rep must change a price just to get the quote moving.
Where: `backend/app/modules/sales/quotations.py:233-258,262-268,291-297`.
Fix: any successful edit of a rejected quote returns it to draft (clearing `approval_id` and the stale `approval_note` in the
same update), as the line edit does.

### FLOW4-9 (medium) No way back for three requests
Role: employee, finance accountant.
Actual: expense claims, leave, overtime, admin requests, POs, RFQs, quotes and orders can be withdrawn or cancelled; these cannot:
(a) cash advance: no route at all for `requested` (waiting on approval) or `approved` (never released); an approved advance
nobody wants stays in the finance "to release" queue; (b) supplier payment: `ap-payments` has pay and approve only, so a
payment scheduled in error holds `ap.scheduled_minor` on the invoice until it is rejected by an approver, and an approved
one can only be paid; (c) manual journal request: no withdraw for the requester.
Where: `backend/app/modules/expenses/advances.py:236-300`; `finance/invoices.py:800-880`; `finance/ledger.py:343-420`.
Fix: add withdraw routes that call `approvals.withdraw`, restore `ap.scheduled_minor` for (b), and set the document
`cancelled` with an audit row.

### FLOW4-10 (medium) Finance tile opens a different count
Role: finance manager.
Actual: Today "Overdue sales invoices" shows 67 (all businesses) and links to `/finance/sales-invoices?status=overdue`
with no `company`. Treasury lists one business, the remembered one, so the list shows 61 (PH; SG 3, TH 3). P21's rule (a
money tile over several businesses gives one link per business) is followed by Command Deck and not by this tile.
Where: `backend/app/modules/today/sections/department.py:117-123`; compare `dashboard/deck.py` receivables tile `parts[]`.
Fix: return `parts[]` per business as the deck does, or the count of the business the link opens.

## Low

### FLOW4-11 (low) Late badge on open POs
`Orders.jsx` shows a late badge from `days_late`, set only when goods arrive (`receiving.py`); all 65 open POs probed have
`days_late: null`. A PO past the supplier's committed date shows no badge, while the tile and `late=1` filter (which use
`committed_date`) call it late. Where: `frontend/src/pages/purchasing/Orders.jsx:15,47`, `purchasing/router.py:354,425`.
Fix: compute `days_late` in `list_pos` for open POs from `committed_date` and `local_today()`.

### FLOW4-12 (low) Dispatch is one way
`POST /orders/{id}/shipments` consumes reserved stock at once; there is no void or return, and `cancel` refuses once a
shipment exists. A wrong quantity or order leaves the order `shipped`, awaiting a proof of delivery, with stock gone.
Where: `backend/app/modules/logistics/router.py:136-160,247-290`. Fix: "Cancel shipment" before a POD (stock back, status
recomputed), and a return note after.

### FLOW4-13 (low) Rejected commission run is terminal
After rejection the run is `rejected`; every edit, submit and cancel route requires `draft`. HR and finance start a new run and
re-enter adjustments, while a rejected payroll run is recomputed and resubmitted in place.
Where: `backend/app/modules/kpi/commissions.py:299-306,422-516`. Fix: let the run go back to draft with its adjustments.

### FLOW4-14 (low) Resolved means closed for the customer
Portal replies need an open ticket (`OPEN_STATUSES` excludes `resolved`); a customer whose fix failed must open a new ticket,
which starts a fresh SLA and does not count as a reopen or break first-time fix. Staff can reopen (`resolved -> in_progress`).
Where: `backend/app/modules/portal/views.py:346-352`, `service/common.py:19-30`. Fix: "This did not fix it" on a resolved
ticket (within N days) that reopens it through the same transition.

### FLOW4-15 (low) Leads can stick in converting or attaching
`convert` and `attach` claim the lead (`converting`, `attaching`) and only restore it in an `except`. A process restart in
that window leaves a status that is not in `STATUSES`, hidden from the queue and the status filter, and not retryable.
Where: `backend/app/modules/marketing/router.py:36,164,206-218,252-258`. Fix: restore claims older than a few minutes in a job.

### FLOW4-16 (low) `prospect` is write-only
`convert` creates the customer with `prospect: true`; nothing clears it when the first order lands and no code reads it
(only the competitor equipment rows use their own `prospect`). Where: `marketing/router.py:221`. Fix: clear on first accepted
quote, or drop the field.

### FLOW4-17 (low) `closed` sales order
`closed` appears in `DONE`, the portal filters, the finance sync and the Logistics milestones, but no code writes it, so a
delivered and fully paid order stays `delivered`. Where: `logistics/router.py:42,113`, `portal/views.py:70-72`,
`finance/hooks.py:278`. Fix: set it when delivered and paid (one place, with FLOW4-4's definition), or remove it.

### FLOW4-18 (low) Management department has no head
The Management employees (CEO office) resolve `dept_manager` to `finance_manager` through the default in `chain`
(`heads.get(department or "", "finance_manager")`), so their leave goes to the finance manager then HR, and the CEO's own claim
goes to Finance. P21 states HR's own leave goes to the CEO; that works only because HR is in the rule.
Where: `backend/app/rules/authority.py:119-126`, `DEFAULT_DEPT_HEADS`. Fix: add Management to `department_heads` (CEO) and show
a rules warning when an employee department has no head.

### FLOW4-19 (low) Status machines with no exit
In-progress tickets cannot be cancelled (`in_progress -> on_hold|resolved` only); done and abandoned tasks cannot be reopened
(the Undo fuse is the only chance); an expired quote cannot be reopened (FLOW4-7). Where: `service/common.py:19-30`,
`comms/tasks.py:168,214`.

## Redundancies

### FLOW4-R1 Second Sign-off queue in Expenses
`GET /expenses/approvals` copies the `waiting_on` rule inline (`claims.py:545-558`) and the Expenses > Approvals page shows
the same people twice over (with the Sign-off Desk). Use `approvals.waiting_on` and link to the desk, or filter it by
`doc_type`.

### FLOW4-R2 Open and done lists copied
Open PO: `purchasing/service.PO_OPEN` (the stated one) and `dashboard/common.OPEN_PO` (copy), plus
`frontend/.../Orders.jsx:17,25`. Sales order: `dashboard/common.OPEN_SO`, `logistics/router.DONE` and the literal tuple at
`logistics/router.py:141`, `logistics/orders.py:128`, `support/tools.py:188`, `portal/views.py:70-72`,
`frontend/.../Logistics.jsx:27,37`. Add `OPEN_SO` next to `PO_OPEN` (in `logistics/orders.py`) and import it everywhere.

### FLOW4-R3 Two payment records
`payments` (LOG-07, drives the order) and `receipts` (Treasury, drives the invoice and books) mean different things by
"paid" (FLOW4-4). One of them should be derived from the other.

### FLOW4-R4 Cancelling an approval three ways
`approvals.withdraw` (reason, audit, `decided_at`) is used for claims, POs, quotes and orders, while `hr/time.py:408` and
`hr/payroll.py:349,435` set `status: cancelled` directly with none of that. Route them all through `withdraw`.

### FLOW4-R5 Payroll's two data paths
Expenses, commissions and advances reach payroll through inputs (idempotent, catch-up, held list); leave and overtime
through date-window queries (FLOW4-5). One path would remove the missed-approval class.

## Checked and fine (no entry needed)
Today figures against their lists: Sales open quotations (144) and rep open quotations (41) equal `quotations` filters;
logistics open orders 272 and late 74 equal the filtered lists; open POs 80; service open tickets 314 (page default is open);
HR leave plus overtime waiting 18 equals 10 + 8; Command Deck open quotations, orders, tickets and overdue invoices
(67 across three businesses) agree with their sources. Approvals: reject needs a reason, own request cannot be decided,
concurrent decisions 409, withdraw on quote lost, PO cancelled, order cancelled and claim withdrawn. Payroll run reject,
recompute and resubmit. Expense reimbursement queued to payroll with a held reason when no employee record exists. Portal
quote PO, RFQ and ticket creation notify the right owner. Marketing convert and attach claims are race safe. Leave cancel
after approval frees the days.
