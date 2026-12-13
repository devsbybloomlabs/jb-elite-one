# P27 user flow audit (FLOW3)

Date: 2026-12-13. Branch `p23-sop-day`, working tree as found (other uncommitted work by another agent was present, for
example `CustomerChats.jsx`; findings read the working tree). Method: headless Chrome signed in as each demo role against
http://localhost:3000 and :8001, role-by-role API probes (status codes per role), and a read of the code behind each flow.
Earlier audits (P24 and P25, FLOW and FLOW2) were read first; nothing here repeats them unless it regressed (none did).

Scope covered: rep, sales manager, HR, finance, service engineer, CEO, super admin, portal user. P26 flows: Deal Room
Connect page and fallback, customer Chats tab push and reply, Register webhook, Sign in with Microsoft (mock round trip),
Teams, Save to SharePoint, MCP token create and revoke, Report Grid, ranking and monitoring exports, payslip item add and
edit, reason for loss.

Not tested (and why): anything against a live Connect or Microsoft tenant (mock only); the Teams tab inside Teams; the
creation and deletion of payslip items (the automation guard refused writes of payroll data, so that flow was read from code
and from the rendered pages); photo clock-in and the composer (no writes of attendance rows). Side effects left on the dev DB,
all cleaned up except where noted: Connect webhook registered then removed; Microsoft sign-in and Outlook switches turned on
then cleared and the rep's Microsoft link removed; four MCP tokens created and revoked (revoked tokens stay in the list, see
FLOW3-19); mock Connect contacts pushed and three simulated inbound messages plus one reply on CUS-0005 (not removable).

Severity: high = a feature the plan marks done does not do its job or loses data; medium = a role gets stuck or misled;
low = rough edge.

## Summary, ranked

| ID | Sev | One line |
|---|---|---|
| FLOW3-1 | high | Loss reasons: two of four "mark lost" paths bypass the picker, so the loss report is 79% "Other" |
| FLOW3-2 | high | HR's People Hub "Expense claims" tab is always empty (HR sees 0 of 317 claims) |
| FLOW3-3 | high | Payslip items: Active checkbox is never sent, "Default amount prefills" is false, new items can never match a payslip line |
| FLOW3-4 | medium | Service engineer's Home, Today and itinerary never show the jobs on their desk |
| FLOW3-5 | medium | Integrations hub reports "Failing" for switched-off Microsoft features and will page super admins on a live tenant |
| FLOW3-6 | medium | Connect page fallback is a dead end for reps (no in-app alternative, wrong advice for non-admins) |
| FLOW3-7 | medium | Customer Chats tab never refreshes; a customer reply waits until the page is reloaded |
| FLOW3-8 | medium | Portal shows "Declined" for any quote staff marked lost (including when the deal was lost internally) |
| FLOW3-9 | medium | Loss report counts deals by created date, not by when they were lost |
| FLOW3-10 | medium | Monitoring sheet leaves out the people with no plan, no post and no clock-in, and lists newest last |
| FLOW3-11 | low | Ranking counts a visit twice (check-in post plus report post) |
| FLOW3-12 | low | Register webhook takes any URL and defaults to the browser's origin, including localhost, then says "registered" |
| FLOW3-13 | low | Mark lost on a quote is a one-way door; a reopened deal keeps a stale lost reason and its quotes stay lost |
| FLOW3-14 | low | Deal stage moves can go backwards through PATCH but not through the shared setter |
| FLOW3-15 | low | Save to SharePoint adds a new copy on every click, cannot replace or remove, and any Sales viewer can save |
| FLOW3-16 | low | Connect deal mirror runs inline on every stage change and fails silently |
| FLOW3-17 | low | Payslip list shows the payroll run number as each payslip's reference |
| FLOW3-18 | low | Report Grid hides a zero value and silently stops at 500 rows |
| FLOW3-19 | low | MCP tokens: revoked tokens listed forever, 90 day expiry with no warning, no cap |
| FLOW3-R1 | redundancy | Bloom Connect is reachable five ways with two different behaviours |
| FLOW3-R2 | redundancy | Connect's Deals and Tasks tabs duplicate the Deal Room pipeline and The Desk's tasks |
| FLOW3-R3 | redundancy | Three hub cards for Bloom Connect, three for Microsoft sign-in and mail setup |
| FLOW3-R4 | redundancy | Matrix, Ranking export the same data; Day check lives in the sidebar and in the Team tab row |
| FLOW3-R5 | redundancy | Expense claims exist in People Hub and in Expenses with different visibility |

## High

### FLOW3-1 (high) Two of the four "mark lost" paths skip the reason picker
Role: sales rep, sales manager.
Steps: Pipeline, drag a card to Lost or use the card's stage select (both show the Price / Chose a competitor / ... picker).
Then open a deal sheet and use "Update this deal" with Stage Lost, or open a quotation and press Mark lost.
Expected: every route into Lost asks for one of the company's reasons, so the P26F loss report groups them.
Actual: the quotation dialog is a free text "Reason" field and the deal sheet's update form uses its Remarks box as the
reason. Free text only counts when it starts with a known reason and a colon (`_reason_key`), so everything else lands in
"Other". Live data from `GET /api/opportunities/loss-report`: 126 lost, 100 under "Other" (79%, value 5,543,190.00),
26 under "Price". Marking the last open quotation lost also moves the deal to Lost with that free text.
Where: `frontend/src/pages/sales/QuoteDetail.jsx:49,132-134`; `frontend/src/pages/sales/pipeline/DealSheet.jsx:61-62,76`
(compare `pages/sales/lostReason.jsx`, used by `deals.jsx:56` and `pipeline/Board.jsx:437`); `backend/app/modules/sales/pipeline.py:282-299`.
Fix: use `LostReason` in the quote dialog and in the deal sheet when the stage is Lost (send "Reason: note"). Make the
server normalise: on `PATCH` and `/quotations/{id}/lost` reject a reason whose prefix is not in `loss_reasons` unless it is
exactly "Other: ..." so the API cannot reintroduce free text. Keep Remarks separate from the reason.

### FLOW3-2 (high) HR cannot see any expense claims in the People Hub tab built for them
Role: HR officer.
Steps: People Hub, Expense claims.
Expected: the Manager-style list of claims being reimbursed through payroll (the tab's own copy says so), with the
All / Submitted / Approved / In payroll / Reimbursed filters.
Actual: "No expense claims you can see. Expenses decides who sees which claim". `GET /api/expenses/claims` returns 317
for finance, CEO and admin and 0 for the HR officer (also 0 with `status=approved`), who has no Expenses entry in the
sidebar either. The tab's "Open Expenses" link leads nowhere useful for this role. HR runs the payroll that reimburses these
claims and so cannot check what is in a run.
Where: `frontend/src/pages/hr/Manager.jsx:163-191`; claim visibility in the expenses module.
Fix: give HR (hr:view) read access to approved and in-payroll claims for their companies in the claims list (not the
approval step), or point the tab at the payroll inputs queue that HR can already open (`/hr/payroll`). Either way a tab
that is empty by design for its own audience should not ship.

### FLOW3-3 (high) Payslip item add and edit change nothing that a payslip or a payroll run can see
Role: HR officer.
Steps: People Hub, Payslip earnings items, New item "Transport allowance", account 6100, default amount 1,500; or edit any
item and untick Active.
Expected: the item exists on payslips (default amount prefilled, as the dialog hint says) and Off switches it off.
Actual: (a) the edit dialog shows an Active checkbox but `save()` builds `{name, account, default_amount_minor}` and never
sends `active`, so switching an item off does nothing and the status badge stays "Active". (b) The hint "Prefills fixed
allowances and deductions" is not true: nothing outside `hr/manager.py` reads `payslip_items` or `default_amount_minor`;
payroll writes its own lines. (c) A new item gets `match: []` (the form has no way to set it and `ItemPatch` cannot change it),
so it never matches a payslip line: payslips 0, total 0 forever (the seeded "Adjustment" row shows the same). (d) Statutory
rows open the editor on click but cannot be deleted; the dialog does not say so.
Where: `frontend/src/pages/hr/Manager.jsx:125,141,149,152-154`; `backend/app/modules/hr/manager.py:131-143,181-205`.
Fix: send `active` from the dialog; either let payroll read items (default amounts, active flag, account) or relabel the
page as a report mapping and drop the "prefills" hint; add a "Matches payslip lines" field (and allow it in `ItemPatch`)
or hide "New item" until payroll can use it. The same screen is where an accountant expects to add a pay component, so this
needs a product decision, not only a patch.

## Medium

### FLOW3-4 (medium) The engineer's day does not contain their jobs
Role: service engineer (Arnel Torres).
Steps: sign in, land on Home Base, open Today, open Itinerary, then open Service, My jobs.
Expected: Home or Today says how many jobs are on the engineer's desk; the day plan (the SOP says plan, then clock in) offers
the day's work orders.
Actual: Home shows 0 tasks and 0 approvals, `/today` shows "My open tasks 0, Nothing is waiting on you right now", the
Itinerary day is empty, while My jobs lists several "On site: file the report" work orders (`GET /api/today/sections/my_open_jobs`
returns 117 open, 27 today). The section exists but no screen includes it (`service_engineer` has no `register_screen`,
and landing falls back to Home). Itinerary has no work order source, so the engineer retypes the day (or ignores the
plan gate).
Where: `backend/app/modules/today/sections/personal.py:86`; `today/registry.py` (no engineer screen); `frontend/src/lib/landing.js:33-41`;
`backend/app/modules/itinerary/service.py` (no `work_orders`).
Fix: register an engineer screen (my_open_jobs, jobs needing the after-work report, tickets assigned) and land engineers on
it; add a work orders source to `itinerary.service.day_items` so a day with jobs is a planned day.

### FLOW3-5 (medium) Switched-off Microsoft features show as Failing, and page super admins on a live tenant
Role: super admin.
Steps: Control Room, Integrations (nothing configured).
Expected: unused optional features read Off or Optional (as SharePoint does).
Actual: header "3 failing"; Sign in with Microsoft, Outlook calendar and Teams app and bot are red because their checks
return `ok: False` when the feature is off ("Switch ... on and fill the IDs"). Each scheduled check is recorded, so uptime
reads 25 percent. For a live (graph) mode the alert rule fires after 2 failed checks, so a tenant that connects mail but
does not want Outlook sync would get "Outlook calendar is failing" alerts. Pressing Save then Test turns them green in
mock mode, which hides the issue in demos.
Where: `backend/app/integrations/registrations_m365.py:20-26,64-69,138-143`; `backend/app/core/integrations.py:134-170,200-211`.
Fix: when the feature switch is off return a skipped result (`skipped: True`, health Off) instead of `ok: False`. Only a
switched-on feature that cannot reach Microsoft should fail.

### FLOW3-6 (medium) Connect page fallback leaves a rep with nothing to do
Role: sales rep, sales manager.
Steps: Deal Room, Connect (Chats, Contacts, Deals, Tasks).
Expected: a way to work with customers' chats when the embed cannot load.
Actual: "BloomConnect couldn't load here ... ask an admin to set a framing-friendly address" with Retry and Open in new tab
(a different login and no JB context). The fallback never mentions the working in-app alternative, the customer page's
Chats tab. The message blames the site, not the missing configuration (mock mode with no API key renders the same screen), and
the advice is for admins only.
Where: `frontend/src/components/bloom/BloomEmbed.jsx:76-85`; `frontend/src/pages/sales/Connect.jsx`.
Fix: for the Chats section show "Chat with a customer from their page" with a customer search (links to
`/sales/customers/{code}` Chats tab); show a short "Connect is not set up yet" state when `/connect/status` has no key.

### FLOW3-7 (medium) The customer Chats tab never updates itself
Role: sales rep.
Steps: open a customer, Chats; simulate or receive an inbound message (`POST /api/connect/mock/event` shows the message
only after the page is reloaded).
Expected: a thread behind a "reply" box refreshes when the customer answers; unread is marked.
Actual: one `useApi` call; no `useLive`, no polling, no unread dot. The webhook already posts a Story and can publish a
live event. A rep waiting for a customer's WhatsApp answer stares at a stale thread, and a reply sent after the customer
already wrote twice is sent blind.
Where: `frontend/src/pages/sales/CustomerChats.jsx` (no live hook); `backend/app/modules/connect/sync.py` (webhook).
Fix: publish a `connect.message` live event per customer from the webhook and `useLive` it in the tab (`lib/live.js`);
refresh after send already works.

### FLOW3-8 (medium) The customer is told a quote was "Declined" when staff only closed it
Role: portal user, sales rep.
Steps: a rep marks a quotation lost (or marks the deal lost, which closes every open quote on it), then the customer opens
Quotes and RFQs.
Expected: "Closed" or "No longer available", or only Declined when the customer declined.
Actual: status `lost` is shown as "Declined" (and filter "Declined or expired") even when the reason is "Chose a competitor",
"No response" or "Bad timing". The portal user of CUS-0003 sees a long list of Declined quotes. Staff say Lost, customers
see Declined: two words for one status.
Where: `backend/app/modules/portal/views.py:27`; `frontend/src/pages/portal/ui.jsx:47`; `portal/Pricing.jsx:37`.
Fix: separate customer-declined from staff-closed: show "Closed" for staff closes (keep the reason private), "Declined"
only when the customer pressed Decline.

### FLOW3-9 (medium) The loss report counts by creation date
Role: sales manager, CEO.
Steps: Pipeline, Why deals were lost, default 90 days.
Expected: deals lost in the period.
Actual: `_range_filter` filters on `created_at`, so a deal created 4 months ago and lost yesterday is missing, and a deal
created and still open is not "lost in the period" either. The Pipeline summary uses the same filter for its own purpose,
so the two screens agree with each other and not with the title.
Where: `backend/app/modules/sales/pipeline.py:196-208,293-299`.
Fix: filter lost deals on `stage_changed_at` for the loss report only.

### FLOW3-10 (medium) Monitoring sheet omits the people it should catch
Role: sales manager, HR.
Steps: Team, Monitoring sheet, default last 7 days.
Expected: planned itinerary against actual activity per person and day, including the people who did nothing.
Actual: a row exists only when the person has a plan, a post or an attendance row (`if not (pl or ac or at): continue`),
so a person with no plan, no clock-in and no posts is simply absent: the worst case is invisible. Rows run oldest first, so
the current day is at the bottom of a long list. Range is limited to 31 days with a 422 the page does not explain.
Where: `backend/app/modules/activity/team.py:160-176`; `frontend/src/pages/` Team monitoring view.
Fix: add an option (default on) to list working days with "No record" for scheduled people; sort newest first; show the
31 day limit in the date pickers.

## Low

### FLOW3-11 (low) Ranking points count a visit twice
A visit check-in posts `visit_checkin` and its minutes post `visit_report`; both map to `visit` (weight 3), so one visit with
minutes scores 6. One seeded rep shows 271 "visits" in 30 days. Quotes and POs come from records, so mixing sources hides
the skew. Where: `activity/team.py:91-96`. Fix: count `visit_checkin` only, or `visit_report` only, or dedupe by visit id.

### FLOW3-12 (low) Register webhook accepts any address
Role: super admin. `POST /api/connect/webhook/register` with no body registered `http://localhost:3000/api/connect/webhook`
and returned `registered: true`; a body `url` is not checked against `core/netguard.public_url`. In live mode Connect would
accept an address it can never reach and the hub shows a green "webhook registered". Where: `modules/connect/router.py:98-108`.
Fix: refuse localhost and private addresses when `BLOOM_CONNECT_MODE=live`; show the registered URL on the card with
"Send test event".

### FLOW3-13 (low) Mark lost is a one-way door for quotes
A lost quotation cannot be reopened or revised; its stock reservation is released. Moving the deal back out of Lost (allowed
in the UI) leaves its quotes lost, so the rep must write a new quote. The deal also keeps its old `lost_reason`: moving it to Lost again
through the API without a reason silently reuses the old one (`pipeline.py:404`) and closes quotes with it.
Where: `sales/quotations.py:341-383`, `pipeline.py:402-423`. Fix: a "Reopen" on lost quotes (re-reserve stock, with the
shortfall check) and clear `lost_reason` when a deal leaves Lost.

### FLOW3-14 (low) Two stage rules
`PATCH /opportunities/{id}` allows any stage change except from Won; `pipeline.set_stage` (used by quotes, visits, mirror)
refuses to go backwards. A rep can drag Quoted back to RFQ on the board, but a quote event never will, so the board and
quote status can disagree. Where: `pipeline.py:124-136` and `388-423`.

### FLOW3-15 (low) Save to SharePoint
Every press creates a new file in SharePoint (a quotation is rendered again with a fresh suffix); there is no replace, no
remove link, and only the newest "Saved copy" shows. Any user with Sales view can save (no edit check). The enabled flag is a
module level cache, so an admin who switches SharePoint on after a page loaded sees no button until a full reload. Plan
notes that only quotations and uploaded files are supported; invoices, POs and reports have no button.
Where: `modules/m365/sharepoint.py:34-45,64-98`; `components/SaveToSharePoint.jsx:12-13`.
Fix: overwrite the previous copy for the same quotation number (or disable after the first save until the quote changes),
require `sales:edit`, drop the module cache.

### FLOW3-16 (low) Connect deal mirror runs in the request
`pipeline.set_stage` and `PATCH` await `mirror_opportunity`, which makes up to three Connect calls (pipelines, update, move)
before the board responds, and `_safe` swallows every error. In live mode a slow Connect slows every drag, and a failed
mirror is invisible (no "not synced" mark on the deal, no retry). Where: `modules/connect/sync.py:354-382`.
Fix: run it as a background task with a retry and a per-deal sync status.

### FLOW3-17 (low) Payslip reference is the run number
People Hub, Payslips: every payslip in a run shows the same Reference (for example PAY-PH-2026-0003 on Alex Rivera and Ana
Villanueva). The Manager shape has one reference per payslip, and the opened form's title repeats the run number.
Where: `backend/app/modules/hr/manager.py:103`. Fix: number the payslip (run number plus employee number) for display.

### FLOW3-18 (low) Report Grid edges
A zero value (`v or ""`) renders blank, and the grid stops at 500 rows (5,000 in export) without saying so.
Where: `activity/team.py:210-216,240`. Fix: show 0, and show "showing the newest 500 of N".

### FLOW3-19 (low) MCP tokens
Revoked tokens stay in Account > Settings and the admin list forever (26 of 26 listed were revoked on one test account after
the audit's own cleanups); tokens expire after 90 days with no warning, so a connected Claude or Connect bot stops working
with a plain 401; there is no cap on active tokens per person. Where: `/api/mcp-tokens`. Fix: hide revoked after 30 days,
notify 7 days before expiry, cap at 5.

## Redundancies

### FLOW3-R1 Bloom Connect has five doors
Deal Room tab "Connect", the "Bloom Connect" button in the pipeline header, Spotlight (Marketing) Inbound embed (hard coded
`/v2/chats`), the customer Chats tab, and the deal sheet's "Open in Connect". The first, second and fifth land on the
embed, the fourth is a real in-app thread, the third is a second embed with its own fallback. One embed page plus the
customer Chats tab is enough; Spotlight's Inbound could link to the Deal Room page, and the pipeline button can go.
Where: `pages/sales/Sales.jsx:22`, `components/bloom/BloomLaunchers.jsx`, `pages/marketing/Inbound.jsx:16`.

### FLOW3-R2 Connect's Deals and Tasks duplicate JB's own
The Connect page has Deals and Tasks tabs while the plan says the JB pipeline is the source of truth, and tasks live in The
Desk. A rep can edit a deal stage in Connect that JB then overwrites on the next mirror. Hide Deals and Tasks (keep Chats
and Contacts) or mark them read only.

### FLOW3-R3 Too many hub cards for one product
Control Room, Integrations has Bloom Connect (page), Bloom Connect API and Bloom Connect (MCP), all fed by one
`BLOOM_CONNECT_API_KEY`; Microsoft has mail, Teams, Sign in, Outlook, SharePoint, Teams app and bot, plus Microsoft 365 (MCP),
each asking for the same tenant, client ID and secret (0 of 3 or 0 of 4 on every card). Group each product under one
card with sections, or let the later cards read "uses the mail card's IDs".

### FLOW3-R4 Team views
Matrix and Ranking show Excel and CSV buttons that both call `/activity/ranking/export`; Matrix's export is the ranking
table, not the matrix. Day check is both a sidebar entry and the first tab of the Team shell, but opens a separate page
that repeats the tab row. Fold Day check into the Team shell (`/team/day-check`) and give Matrix its own export or no buttons.

### FLOW3-R5 Expense claims in two places
People Hub has an Expense claims list (FLOW3-2) and Expenses has its own, with different visibility and different statuses
("In payroll" exists only in the People Hub filter). Keep one list and link to it.

## Checked and fine (no entry needed)
Sign in with Microsoft mock round trip (linked user, unknown email, other domain, expired state), MCP token create, use over
`/api/mcp` (173 tools for a rep) and revoke (token rejected at once), Teams status and card routes, webhook receiver (a
signed simulated message matched the customer by email and posted a Story), Register and Remove webhook, ranking, monitoring
and Day check scoping (403 for rep, FSE, accountant, qa; department-scoped for the other managers), portal role gating
(Purchasing sees Orders and Quotes only, others show the not-available screen), loss reasons endpoint, portal and staff routes
have no 4xx on first load for the roles walked.
