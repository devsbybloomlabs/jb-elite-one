# P28 UI/UX and redundancy audit (2026-12-14)

Scope: a whole-frontend sweep (`frontend/src`), weighted to the older module pages (sales, inventory, purchasing, logistics, finance, expenses, hr, kpi, service, field, intel, marketing, support, comms, dashboard, admin, itinerary, today, help) and `components/`. Method: repo-wide greps and small node scans for each shared-component rule in `CLAUDE.md`, an unused-export and unimported-file scan, a route table against `routeIndex.js` check, then headless Chrome screenshots (1440 and 390 wide, light and dark, effects off, signed in as `usr_admin`) of 25 older pages (100 shots; no horizontal overflow and no console errors on any of them). The six that are cited below are in `docs/qa/p28-shots/`. Items fixed in P24, P25 and P27 were not repeated; the P27 fixes held (no `window.confirm`, no `type="month"`, no raw `<select`, no hex colours in `className`, one blob helper in `lib/api.js`, no unimported files). No application code was changed.

Not checked live: Microsoft sign-in, SharePoint and MCP cards (off in this dev setup), the portal at `/portal/*` (reviewed from code only), flows behind data states the dev DB does not have.

Severity: high = wrong or broken for real use, medium = visible inconsistency or likely confusion, low = polish or tidy-up.

## Ranked summary

1. UI4-1 (medium) The manager's Service "Tickets" tab is not highlighted on `/service/tickets`, the address Search and the breadcrumb use.
2. UI4-2 (medium) Thirteen screens build tab-like and filter rows from `Button primary/ghost` (heavy outlined buttons in light mode, no horizontal scroll, mostly no `aria-pressed`), including the Sign-off Desk's own tab row.
3. UI4-3 (medium) A big money tile breaks mid-number ("PHP 732,500,00 / 0") on Radar at 1440.
4. UI4-4 (medium) "Today" and dates built from the browser clock or hand-formatted, not the company zone helpers (about 25 places, four identical UTC-day formatters).
5. UI4-5 (medium) About 15 screens render nothing (not a skeleton) while loading, and a few also never show an error.
6. UI4-6 (low/medium) Chart colours are literal hex and five chart tooltips look different.
7. UI4-7 onward: confirms missing on two reversible-but-important actions, small touch targets, full-page reload link, route index gaps, wording and tidy-ups.

## Findings

### UI4-1 Service "Tickets" tab has no active state at `/service/tickets` (medium)
- Page: Service Bay > Tickets (manager view)
- File: `frontend/src/pages/service/Service.jsx:23`
- What is wrong: the manager tab is `{ to: "/service", end: true }` with no `also`. `/service/tickets` is a real route (`:42`), it is the target in `routeIndex.js`, the breadcrumb says "Service tickets" and ticket links go there, but on that address none of the seven tabs is highlighted. Purchasing, Expenses and Logistics already solve this with `also: [...]` (`Purchasing.jsx:15`, `Expenses.jsx:18`, `Logistics.jsx:362`). The non-manager list at `:32` uses `/service/tickets` as the tab target, so the two roles also reach the same page by different addresses.
- Screenshot: `docs/qa/p28-shots/service-light-d.png` (no tab pill under the top bar).
- Fix: add `also: ["/service/tickets"]` (and `/service/tickets/` detail via prefix) to the manager tab; or make the index route redirect to `/service/tickets` and use that as the one address.

### UI4-2 Filter and tab rows hand-built from `Button` (medium)
- Pages: Sign-off Desk, Notifications, Spotlight Leads, Fieldwork (Visits, Heat map metric, PO matching), Radar Cross-sell, The Desk Inbox categories, Service Dispatch map and Work orders, Treasury Books (credit/debit)
- Files: `pages/Approvals.jsx:279-281` (this is a real tab row: Waiting on me, My requests, Everyone's pending), `pages/Notifications.jsx:53`, `pages/marketing/Leads.jsx:89`, `pages/field/Visits.jsx:119`, `pages/field/Matching.jsx:58`, `pages/field/FieldMap.jsx:111`, `pages/intel/CrossSell.jsx:34`, `pages/comms/Comms.jsx:83`, `pages/service/DispatchMap.jsx:22` and `:69`, `pages/finance/Books.jsx:187`, `pages/hr/Payroll.jsx:67`
- What is wrong: each row is `variant={x === k ? "primary" : "ghost"}`. In light mode the ghost buttons are bordered white boxes with the primary one solid blue, a heavier look than the tab pill used one row above (the Leads and Fieldwork shots show both rows stacked). Only `Notifications` and `Leads` set `aria-pressed`, so a screen reader hears no state on the other eleven. None scrolls sideways on a phone: Sign-off Desk wraps its third chip onto a second line (shot below). The Pipeline "All deals / My deals" switch already uses `RubberSegment pressed`, so the app has two answers for the same control.
- Screenshots: `docs/qa/p28-shots/leads-light-d.png`, `docs/qa/p28-shots/field-light-d.png`, `docs/qa/p28-shots/approvals-dark-m.png`
- Fix: one `FilterChips` (or reuse `RubberSegment pressed` for 2 to 4 options and `TabRow` + `tabClass` with `aria-pressed` for longer lists) and replace the 13 call sites. Approvals' three views should be a `TabRow`.

### UI4-3 Money tile breaks inside the number (medium)
- Page: Radar > Forecast at 1440
- File: `frontend/src/components/biz.jsx:292-300` (`Tile`), used at `frontend/src/pages/intel/Forecast.jsx:99`
- What is wrong: the Target tile shows "PHP 732,500,00" and a lone "0" on the next line. `Tile` sets `[overflow-wrap:anywhere]` on the value, which lets the browser cut between digits when five tiles share a row; the `whitespace-nowrap` span only protects the value when the string matches the `PHP 1,234` pattern after `CountUp`. The same class on `Figure` size `lg` (`biz.jsx:275`) cuts numbers the same way on narrow grids.
- Screenshot: `docs/qa/p28-shots/radar-light-d.png`
- Fix: make the number itself `whitespace-nowrap` and let the currency code drop to its own line or shrink with `clamp`; reserve `overflow-wrap:anywhere` for text values only. Add a Jest case with a nine-digit amount.

### UI4-4 Dates and "today" outside the company-zone helpers (medium)
- Files (browser clock as "today"): `pages/logistics/Logistics.jsx:22`, `:313`, `:336` (`new Date().toLocaleDateString("en-CA")` decides "past due" and the default delivered date), `pages/service/common.jsx:53`, `pages/hr/Payroll.jsx:222`, `pages/dashboard/Reports.jsx:27` (file name), `components/layout/routeIndex.js:293` (UTC day for tax-form due dates), `pages/hr/Statutory.jsx:29`, `pages/finance/TaxForms.jsx:186`, `pages/finance/Budget.jsx:47`, `components/ui/MonthInput.jsx:16` (year only), `pages/home/Team.jsx` (already in UI3-9, still open). Fix with `companyToday()` from `lib/format.js:67`.
- Files (hand-formatted day or time): `components/attendance/ClockDialog.jsx:26`, `components/today/TodayScreen.jsx:20`, `pages/home/Home.jsx:31`, `pages/itinerary/Itinerary.jsx:29-32`, `pages/service/MyJobs.jsx:50` (`toLocaleTimeString` in the device zone on a job time), `pages/service/WorkOrders.jsx:43,59,62,95`, `pages/kpi/Commissions.jsx:26`, `pages/hr/payslipExport.js:8`, `pages/portal/ui.jsx:36`, `components/feed/ActivityCharts.jsx:16`, `pages/dashboard/Deck.jsx:87`.
- Redundant formatters: four copies of the same "UTC day, medium" formatter exist beside `fmtDate` (which already handles date-only strings, `lib/format.js:37`): `pages/sales/CustomerDetail.jsx:79`, `pages/sales/EquipmentDue.jsx:7`, `pages/service/common.jsx:56` (`fmtDay`), and an inline copy in `pages/sales/Quotations.jsx:50`. Two copies of `plural` (`pages/home/Team.jsx:18`, `lib/format.js:99`), per-module `pct`/`num`/`n` helpers (`pages/marketing/Credits.jsx:11`, `Campaigns.jsx:9`, `pages/kpi/common.jsx:32`, `pages/service/common.jsx:49`) and a local `money` in `lib/api.js:63`.
- What is wrong: a person whose phone is not on Manila time sees "late"/"past due" and "today" a day off, and a job time that differs from the one on the ticket. The duplicates will drift from `fmtDate`.
- Fix: swap each for `companyToday`, `fmtDate`, `fmtDateTime`, `fmtWeekday` and add the few missing ones (`fmtDayShort`, `fmtTimeOfDay`) to `lib/format.js`; delete the copies.

### UI4-5 Blank while loading, and a few missing error states (medium)
- Files that return `null` until data arrives (a blank block, no skeleton): `pages/finance/Bank.jsx:19`, `Receivables.jsx:23`, `Overview.jsx:38`, `Budget.jsx:21` and `:52`, `pages/account/MyWork.jsx:187` and `:252`, `pages/support/Support.jsx:18`, `pages/kpi/common.jsx:163`, `pages/sales/PortalAccessCard.jsx:22`, `pages/portal/Users.jsx:31`, `pages/hr/Hr.jsx` (Suspense). Seven `<Suspense fallback={null}>` wrap whole module bodies: `pages/service/Service.jsx:39`, `pages/field/Field.jsx:22`, `pages/finance/Finance.jsx:46`, `pages/account/Account.jsx:37`, `pages/account/MyWork.jsx:500`, `pages/dashboard/deckParts.jsx:38`.
- No error state at all: `pages/finance/Bank.jsx:17` (reconciliation summary: a failed call leaves an empty page header with no message), `pages/admin/integrations/Monitoring.jsx` (`useApi` without `error`), `pages/marketing/Marketing.jsx`, `pages/finance/Reports.jsx`, `pages/sales/pipeline/LossReport.jsx`.
- Plain "Loading" text instead of `SkeletonRows`: `pages/intel/Briefs.jsx:58`, `pages/hr/DayCheck.jsx:34` and `:81`, `pages/hr/Recruitment.jsx:128`, `pages/hr/Payroll.jsx:175`, `pages/finance/TaxForms.jsx:287`, `pages/service/MachineDetail.jsx:284`, `pages/admin/integrations/Monitoring.jsx:74`, `pages/account/Settings.jsx:160` and `:225` (and `:142`, `:191` swallow a failed load as an empty list), `pages/help/Help.jsx:151`, `pages/portal/Portal.jsx:26`.
- Fix: one `<LoadOrError state={...}>` wrapper (skeleton, then `Alert` with Retry) used by these; `PageLoad` as the Suspense fallback.

### UI4-6 Chart colours and tooltips (low/medium)
- Files: literal `#1F99DD`/`#f87171`/`#D18A2A` in chart props at `pages/finance/Overview.jsx:123`, `pages/finance/Budget.jsx:87`, `pages/service/MachineDetail.jsx:96-97`, `components/feed/ActivityCharts.jsx:14`, `pages/kpi/common.jsx:126`, `pages/comms/Tasks.jsx:41` (CLAUDE.md says charts read `useChartColors()`); SwipeRow colours `#16a34a`/`#dc2626` repeated at `pages/Approvals.jsx:266`, `pages/expenses/Approvals.jsx:27`.
- Five chart tooltips with five looks: `components/feed/ActivityCharts.jsx:18` (raised, no border), `pages/dashboard/Deck.jsx:89` (pill), `pages/finance/Overview.jsx:15` (1 px border, which dark mode avoids), `pages/finance/Budget.jsx:86` and `pages/service/MachineDetail.jsx` (library defaults with `TIP`). `ActivityCharts.jsx:85` and `pages/field/Targets.jsx:59` have no `isAnimationActive={!reducedMotion()}` on the line (checked for `Line`; confirm the rest).
- Fix: one `ChartTip` component and `useChartColors().accent/warn/danger`.

### UI4-7 Two unconfirmed state changes (low/medium)
- `pages/account/MicrosoftSettings.jsx:39` "Unlink" calls `DELETE /m365/link` straight away. It drops calendar sync, send-as-me and Teams briefs, all other disconnect actions in Settings (passkey, device, session, token) use `useConfirm`.
- `pages/support/Support.jsx:128` unlinks a client's Teams account inside the link dialog with no confirm (it changes who the AI will answer).
- `pages/comms/Comms.jsx:208` "Mark as closed" and `pages/sales/PortalAccessCard.jsx:83` "Decline" are one click; both are reversible by staff but the decline emails nobody and is hard to find again. Add `useConfirm` or an Undo toast (`deferWithUndo`).

### UI4-8 Touch targets under 44 px (low)
- Controls that are `h-7`/`h-8`/`h-9`/`min-h-9` without `hit-44`: `pages/admin/TemplateBuilder.jsx:47-49` (move up, down, remove, 36 px), `pages/comms/TaskSheet.jsx:141` and `:172`, `pages/itinerary/Itinerary.jsx:116-121` (the per-entry Edit/Skip/Cancel/Remove row, `min-h-9`, in the app's main phone screen), `pages/hr/Recruitment.jsx:41-43` (has `max-sm:min-h-11`, fine), `pages/hr/Employees.jsx:111`, `pages/dashboard/AskPanel.jsx:36,42`, `pages/service/Assistant.jsx:34`, `pages/help/Help.jsx:43`, `pages/assistant/AceChat.jsx:234,298,302`, `components/layout/CommandPalette.jsx:258`, `lib/tour.jsx:254`, `components/feed/PhonePost.jsx:45`, `pages/assistant/Ace.jsx:46` (28 px delete).
- Fix: add `hit-44` (invisible hit area) or `max-sm:min-h-11`; the Itinerary row is the one that matters most.

### UI4-9 Full-page reload link and route index gaps (low)
- `pages/sales/Pipeline.jsx:65`: the quiet-deals list uses `<a href={"/sales?deal=" + id}>`, a full page reload where the rest of the app navigates in place. Use `Link`.
- `components/layout/routeIndex.js` has no entry for: `/account/work/expenses`, `/sales/connect/deals` and `/sales/connect/tasks` (the Connect sections that exist in `connectPaths.js`), `/hr/payroll-reports/summary-employee`. Redirect-only routes (`/finance/receivables` and friends, `/service/contracts`, `/intel/forecast`) are correctly absent.

### UI4-10 Wording and small copy problems (low)
- Plural hacks: `pages/service/Tickets.jsx:92` ("314 ticket(s), 25 past SLA on this page"; use `plural()`; "on this page" is also unclear, it counts the page of 25 against the total of 314), leave titles built by the server ("2 day(s)" in the Sign-off Desk shot).
- "Drag a deal to move it to another stage" is shown on a phone where dragging a column is not the way (`pages/sales/Pipeline.jsx` header text, seen in the 390 px dark shot, not kept); show it only above `sm`.
- "Try again" (6) and "Retry" (5) both used for the same button; "Remove" (21) vs "Delete" (1) vs "Turn off" for the same kind of action (Geofences says "Area turned off" for a delete).
- Money fields in the authority matrix show raw digits (`10000`, `500000`) and `Up to (PHP)` has no separators (`pages/admin/Rules.jsx:46`, `docs/qa/p28-shots/rules-light-d.png`); the same screen has the Always switch with a black thumb on a grey track in light mode, which is easy to misread.
- `type="date"` inputs show the browser's `mm/dd/yyyy` ("12/14/2026" in the Radar shot) beside "Dec 14, 2026" everywhere else; acceptable, but note it for the form audit.

### UI4-11 Duplicated building blocks (low)
- `Row`, `Card`, `Section`, `Tile`, `Figure` are each defined 3 to 8 times: `Row` at `components/layout/MeSheet.jsx:53`, `components/onboarding/chapters.jsx:137`, `pages/AiReviews.jsx:266`, `pages/finance/common.jsx:55`, `pages/sales/pipeline/DealSheet.jsx:43`, `pages/itinerary/Itinerary.jsx:88` (these are different widgets sharing a name, so rename the generic ones); but three `Figure` wrappers (`pages/hr/common.jsx:36`, `pages/kpi/common.jsx:96`, `pages/expenses/common.jsx:178`) differ only by size, and `pages/portal/ui.jsx` keeps its own `Textarea`, `fmtDate`, `TONE`, and `components/biz.jsx:476` a second `TextArea` beside `components/ui/index.jsx:108`.
- `STATUS` tone maps: 14 `const STATUS`/`TONE` objects across pages (`pages/admin/Import.jsx:11`, `pages/finance/TaxForms.jsx:28`, `pages/hr/Parallel.jsx:12`, `pages/intel/Markets.jsx:17`, `pages/Notifications.jsx:16`, and others) beside the shared `Status` in `components/biz.jsx:134`. Check them against `Status` for status words that get different colours on different screens.
- Unused exports (safe to delete): `components/ui/InfoTip.jsx` `WithInfo`, `lib/brand.js` `brandWithPlain`, `lib/bugsmash.js` `bugsmashSettled`, `lib/motion.js` `EASE_IN_OUT`, `lib/glossary.js` `GLOSSARY_KEYS`, `lib/webpush.js` `unsubscribePush` (nothing calls it; check that Settings > notifications off really drops the browser subscription), `lib/scrollLock.js` `isScrollLocked`, `lib/routeTransition.jsx` `routeTransitionRunning`.
- No unimported files remain and no page is reachable under two live addresses (the aliases all go through `Moved`).

### UI4-12 Rules and Day check pages on a phone (low)
- `pages/admin/Rules.jsx` on a phone lists all 40 plus rules before the editor, so opening a rule means scrolling a screen and a half first (seen in the 390 px dark shot, not kept). Show the list as a picker sheet or collapse it once a rule is open.
- `pages/kpi/Dashboard.jsx` "By department" table (1440 light shot, not kept) clips its right columns beside the Top reps card at 1440 (Attendance is cut at the card edge) with no scroll hint; give the table its own horizontal scroll shadow or stack the cards under 1536.
- Dev data noise visible in screenshots (not code): "Clock 0fjxkm" reps with 0% in Top reps, `=HYPERLINK(...)` as a lead name (shown safely as text, good), 307 pending leads. The demo reset script removes them.

## Checked and fine
- No `window.confirm/prompt/alert`, no `type="month"` outside `MonthInput`, no raw `<select`, no `bg-black` surface (only overlay scrims, the camera frame and fill tints on `HoldButton`), no hex colour in a `className`, no `bg-white` surface (the two hits are the foreground-on-surface badges in `Sidebar.jsx:156` and `Card.jsx:16`, which flip correctly).
- One blob helper (`lib/api.js`); no `<a href>` to export URLs; every list export goes through `ExportButtons`/`downloadBlob` (Pipeline has its own button but uses `downloadBlob`).
- Every overlay with `fixed inset-0` or a portal either uses `useScrollLock` or is non-modal (`MultiStepLoader` is a non-blocking toast, `GlideSelect` a popover); `BirSheet` is an inline sheet.
- Every module router ends with `NotFound` or a `*` route; only `Pipeline.jsx:65` uses a hard link for an in-app address.
- Destructive deletes (`api.delete`) all confirm (hold-to-confirm where irreversible); money-moving cancels use a reason dialog.
- Inputs: all `Input`/`Select`/`Textarea` wrappers carry a visible label; the raw `<input>` in feeds and composers have `aria-label` or an `id`+label; checkboxes use `accent-jb`.
- Em dashes: none in UI strings (the one hit is the glossary test that forbids them).
- Screenshots at both widths and both themes showed no horizontal overflow and no console errors on the 25 pages.
