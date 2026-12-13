# P27 UI/UX and redundancy audit (2026-12-13)

Scope: the P26 screens (Connect page, customer Chats tab, lost reason and loss report, People Hub Manager screens and SideList, Team, tag page, quick actions, bookmarked tags, Connected apps, Linked Microsoft, Integrations MCP pieces, Teams tab, SaveToSharePoint, Login Microsoft button, ExportMenu), then a frontend wide redundancy sweep. Screenshots were taken headless (Chrome, 1440 and 390 wide, light and dark, effects off) against the running dev servers as `usr_admin`; the ones that matter are in `docs/qa/p27-shots/` (named `<page>-<theme>-<d|m>.png`; only the six cited below are kept). Items already fixed in P24 and P25 are not repeated. No application code was changed.

Not checked live (not reachable in this dev setup): the Microsoft button on Login and the Linked Microsoft card (both hidden until an admin switches Microsoft sign-in on), the MCP cards in Integrations, SaveToSharePoint (hidden until SharePoint is on). These were reviewed from code only.

Severity: high = wrong or broken for real use, medium = visible inconsistency or likely confusion, low = polish or tidy-up.

## Ranked summary

1. UI3-1 (medium) Customer Chats tab scrolls the whole page on open and hides the header.
2. UI3-2 (medium) Eleven hand-rolled blob download helpers beside `downloadExport` and `downloadFile` (two of them identical); three export button groups with different order and look.
3. UI3-3 (medium) People Hub Manager screens hand-roll two pill rows instead of `TabRow`/`tabClass`.
4. UI3-4 (medium) Account Settings: Linked Microsoft card rebuilds `Section`/`Row`/`Toggle`, and Connected apps and Linked Microsoft are missing from `routeIndex.js`.
5. UI3-5 (medium) Deal Room has two entry points to Bloom Connect (a "Connect" tab and a header button) and the page shows two headers.
6. UI3-6 (low/medium) Touch targets under 44 px on the new Connected apps rows; loading and error states missing on several new screens.
7. UI3-7 onward: naming, glossary duplicates, a11y of the lost reason picker, and tidy-ups.

## Findings

### UI3-1 Customer Chats tab scrolls the page away on open (medium)
- Page: customer page > Chats (`/sales/customers/CUS-0003?tab=chats`)
- File: `frontend/src/pages/sales/CustomerChats.jsx:45`
- What is wrong: `end.current.scrollIntoView({ block: "nearest" })` runs on mount and on every contact switch. It scrolls the window, not just the thread box, so the page lands partly scrolled: the top bar, customer name and part of the profile card are off screen, and on a phone the page jumps under the user's thumb. Visible in both shots (the top bar is gone, the first bubble is clipped at the top).
- Screenshots: `docs/qa/p27-shots/cust-chats-light-d.png`, `docs/qa/p27-shots/cust-chats-dark-m.png`
- Fix: scroll only the log container (`logRef.current.scrollTop = logRef.current.scrollHeight`), and only after a new message or a contact switch, not on first paint of the tab.

### UI3-2 Download helpers and export buttons are duplicated (medium)
- Pages: every report and export screen
- Files:
  - `frontend/src/lib/api.js:115` (`downloadExport`) and `:134` (`downloadFile`) are the same 15 lines apart from the URL and fallback name.
  - Hand-rolled blob plus anchor copies: `pages/intel/Forecast.jsx:45`, `pages/sales/Pipeline.jsx:110`, `pages/sales/QuotePrint.jsx:29`, `pages/dashboard/Reports.jsx:22`, `pages/admin/Import.jsx:28`, `pages/kpi/Incentives.jsx:20`, `pages/hr/DayCheck.jsx:28` (also a CSV writer), `pages/hr/payslipExport.js:49`, `pages/hr/Statutory.jsx:40`, `pages/finance/TaxForms.jsx:36`. `Statutory.jsx` and `TaxForms.jsx` use raw `fetch` with their own token handling and no `revokeObjectURL` delay.
  - Three export button groups: `components/ui/DataTable.jsx:94` (CSV then Excel, text buttons), `components/ui/ExportMenu.jsx` (Excel then CSV, ghost Buttons, hard-coded `report.xlsx`/`report.csv` names, 2 callers: `Team.jsx`, `ReportGrid.jsx`), `pages/dashboard/Reports.jsx:49` and `pages/intel/Forecast.jsx:90` (their own).
- What is wrong: one job, many copies. Error handling differs (some toast nothing on failure), the order and look of Excel/CSV differ screen to screen, and the P25 rule "exports use the header, never a URL token" has to be kept in 12 places.
- Fix: one `downloadBlob(path, params, fallbackName)` in `lib/api.js`; make `downloadExport` call it; replace the ten copies. One `ExportButtons` component (DataTable toolbar and ExportMenu both use it), one order (Excel, CSV).

### UI3-3 Manager screens hand-roll tab pills (medium)
- Page: People Hub > Expense claims, Payroll reports
- File: `frontend/src/pages/hr/Manager.jsx:177` (status chips) and `:231` (report switcher)
- What is wrong: both rows use their own pill classes (`bg-white/[0.1] font-semibold`) instead of `TabRow` plus `tabClass` from `lib/tabs.js`. They look different from the tab rows one click away (active pill is grey, not the blue tab pill) and they do not scroll on a phone (`flex-wrap`). This is the only file in the app using that class. The status chips are really a filter, so a `RubberSegment pressed` or `TabRow` is right, not a bespoke style.
- Screenshot: `docs/qa/p27-shots/hr-reports-dark-d.png`
- Fix: report switcher becomes `TabRow` + `NavLink` with `tabClass`; status filter becomes `TabRow` of buttons (`aria-pressed`).
- Also in this file: `payCols = (cur) =>` (line 28) takes a parameter it never uses; `ExpenseClaims` loads `limit: 200` with no pager or total, so claims past 200 silently disappear (`:168`); `PayslipForm` returns `null` while loading (`:72`) so a phone shows a blank page (use `SkeletonRows`/`PageLoad`).

### UI3-4 Settings: Linked Microsoft duplicates building blocks; new sections not searchable (medium)
- Page: Account > Settings
- Files: `frontend/src/pages/account/MicrosoftSettings.jsx:15-27` and `:64-70`, `frontend/src/pages/account/Settings.jsx:33-70`, `frontend/src/components/layout/routeIndex.js:215-226`
- What is wrong:
  - The card copies `Section` (same `h2` + rounded box), `Row` (icon tile, title, note) and `Toggle` (label plus switch) markup by hand. Any change to the settings look has to be made twice. The default export is named `LinkedMicrosoft` while the file is `MicrosoftSettings.jsx` and the import is aliased.
  - The Microsoft four-square logo SVG is pasted in `MicrosoftSettings.jsx:67` and `pages/Login.jsx:141` (fill hex values, fine for a logo, but two copies).
  - `routeIndex.js` has Account settings entries for Password, Passkeys, Appearance and so on but none for "Linked Microsoft account", "Connected apps" or "Personal access tokens (MCP)", so Cmd+K cannot find them. Also missing: "Loss report / why deals were lost" (a disclosure on `/sales/pipeline`) and a "Bloom Connect" customer Chats entry is only reachable through the Connect tab.
- Fix: export `Section`, `Row`, `Toggle` from a small `account/kit.jsx` and use them; extract `MicrosoftLogo` once; add the three route index rows.

### UI3-5 Two doors to Bloom Connect and a doubled header (medium)
- Page: Deal Room > Connect
- Files: `frontend/src/pages/sales/Sales.jsx:22` ("Connect" tab), `frontend/src/pages/sales/Pipeline.jsx:193` (`BloomLaunchers` button "Bloom Connect"), `frontend/src/pages/sales/Connect.jsx:27-33`, `frontend/src/components/bloom/BloomEmbed.jsx:19`
- What is wrong:
  - After P26A the Connect page is a Deal Room tab, yet `BloomLaunchers` still draws a second "Bloom Connect" button in the Pipeline header that navigates to the same page. Two ways in, one of them only on one sub-tab. Engage is still a modal while Connect is a page, so the pair is inconsistent. `BloomLaunchers.jsx` also keeps the old `?bloom=connect` redirect code.
  - The page stacks `PageHeader` "Bloom Connect" (with info tip) over the embed's own header bar "BloomConnect chats / Powered by Bloom DevLabs". On a phone that is two titles, a tab row, a third bar with Reload and Open in new tab, and the content. The brand is spelled two ways: "Bloom Connect" (page, glossary, nav, route index) and "BloomConnect" (`BloomEmbed.jsx:19`, `pages/marketing/Credits.jsx:13`, `Leads.jsx:18`, glossary `figures.js:203`).
  - The content height uses a magic `19rem` calc (`Connect.jsx:30`), which leaves a large dead band when the embed refuses to frame (the demo case in the shots).
- Screenshots: `docs/qa/p27-shots/connect-dark-d.png`, `docs/qa/p27-shots/connect-light-m.png`
- Fix: drop the Connect button from `BloomLaunchers` (keep Engage), or drop the tab, not both. Pick one spelling (the page and nav use "Bloom Connect"). Hide the embed's own title bar when it sits under a page header, or hide the page title on phones.

### UI3-6 Touch targets and missing loading/error states on new screens (low to medium)
- `pages/account/ConnectedApps.jsx:128` revoke button is `h-9 w-9` (36 px), the copy button `:28` is `h-8 w-8` (32 px). Neither has `hit-44`. Same file `:115` and `pages/admin/integrations/McpTools.jsx:47` show a bare "Loading" text instead of `SkeletonRows`; `ConnectedApps` swallows a failed load (`.catch(() => setItems([]))`) and then says "No tokens yet", which hides an error.
- `pages/sales/CustomerChats.jsx:48` returns `null` while loading (the tab is blank for a moment); its error `Alert` (`:47`) has no retry. Contact chips are `h-9` (the `hit-44` class rescues the hit area, fine).
- `pages/hr/Hr.jsx:59` wraps the lazy Manager screens in `<Suspense fallback={null}>`, so the first open of Payslips on a phone is an empty column.
- `pages/home/TagPage.jsx:30` shows an empty title (`" "`) and no skeleton while the tag loads, then a red error with no back link when the tag is unknown.
- Fix: add `hit-44` to those two buttons, use `SkeletonRows`, show a retry on the error states, use `PageLoad` as the Suspense fallback.

### UI3-7 Lost reason picker: keyboard and form semantics (medium/low)
- Page: Deal Room > mark a deal lost (Pipeline board and deal sheet)
- File: `frontend/src/pages/sales/lostReason.jsx:20-26`
- What is wrong: the reasons are `role="radio"` buttons in a `radiogroup`, but every one is a tab stop and arrow keys do nothing (a radiogroup is expected to be one tab stop with arrows). Requiredness is faked with a 0x0 hidden `<input required>` that is `aria-hidden` and `tabIndex -1`; a browser validation bubble cannot anchor to it, so submitting with no reason gives no visible message. `bg-jb text-black` for the selected chip is fine in both themes.
- Fix: reuse `RubberSegment` (`name`, radiogroup behavior already there) or add roving tabindex; show the "Pick a reason" message through the form's own disabled/hint state instead of the hidden input.

### UI3-8 Customer Chats uses a raw textarea and a long note dump (low)
- File: `frontend/src/pages/sales/CustomerChats.jsx:96`, `Bubble` at `:15-21`
- What is wrong: it hand-writes a `<textarea>` with its own focus ring instead of the shared `Textarea` in `components/ui/index.jsx:108` (11 raw textareas in the app; this one differs from the others). Notes (visit minutes pushed to Connect) render as one long amber block with 11 px uppercase label; in light mode amber text on cream is low contrast, and a full visit summary fills the thread so the actual messages scroll away.
- Screenshots: `docs/qa/p27-shots/cust-chats-light-d.png`, `docs/qa/p27-shots/cust-chats-dark-m.png`
- Fix: use `Textarea` (or add a `bare` variant), clamp notes to about 4 lines with "Show more", and use the standard `amber-*` light mode step (`index.css` darkens `*-300`, but `text-amber-200` is not covered).

### UI3-9 Team dates ignore the company time zone (low)
- File: `frontend/src/pages/home/Team.jsx:19`, `:119-120`
- What is wrong: `iso()` builds dates from the browser's local clock, so the monitoring sheet default range and the "To" max can be a day off for someone whose device is not in the company zone. P25 moved other screens to the company zone helpers in `lib/format`.
- Fix: use the shared company-zone "today" helper from `lib/format`/`lib/dates` instead of `new Date()`.

### UI3-10 Glossary duplicates inside one file (low)
- Files: `frontend/src/lib/glossary-data/figures.js` keys "my open tasks" (lines 7 and 219), "waiting for your approval" (8 and 220), "open purchase orders" (210 and 223), "open service tickets" (214 and 222).
- What is wrong: the later entry silently wins, so the first is dead text and the two can disagree. Across files the "later wins" layering is documented, but the same key in `columns.js` and `figures.js` for about 25 labels (revenue, late, absent, margin, commission, and so on) hides which text a figure shows versus a column header.
- Missing tips: no glossary entry for "Why deals were lost" (the loss report toggle in `pages/sales/pipeline/LossReport.jsx`), or for the Connected apps figures.
- Fix: delete the eight earlier or later duplicates; add a lint test that fails on a repeated key within one file.

### UI3-11 Hand-rolled SideList-adjacent behaviors (low)
- Files: `frontend/src/pages/hr/Hr.jsx:20-41`, `frontend/src/components/layout/SideList.jsx:38-45`
- What is wrong: on a phone the grouped list is flattened into one tab row of 19 tabs (group headings "Payroll" and "People Hub" vanish, and "Overview" sits next to "Employees" as if it were a payroll item). `HR_NAV` is not filtered by access the way `FINANCE_NAV` is (`pages/finance/kit.jsx:91`), so an HR viewer without edit still sees every entry. A group named "People Hub" sits inside the module also called People Hub. The sticky desktop rail has no `aria-current` on the group-level and uses a rAF scroll listener per instance (fine, only two users).
- Fix: filter `HR_NAV` by `can()` like Finance, rename the second group ("Workforce"), and on phones show a short row (Overview, Employees, Payslips, Payroll runs) plus a "More" sheet, or at least insert separators between groups.

### UI3-12 Settings Connected apps and MCP admin: copy and structure (low)
- Files: `frontend/src/pages/account/ConnectedApps.jsx`, `frontend/src/pages/admin/integrations/AddMcpServer.jsx:23`
- What is wrong: Settings > "Connected apps" is a Section containing one Row "Personal access tokens" which opens a card that itself starts with a paragraph and a "Server address" block, so the information is nested three deep before the first control. Each Row is `defaultOpen` off, so people see only the row title. "MCP" is jargon in the section note (the glossary has no entry). Admin form uses `border border-white/[0.05]` (an outline) in a screen that follows the dark tone-step rule; fine in light mode, a stray outline in dark.
- Fix: open the row by default when no token exists; add the glossary entry "mcp"; drop the outline in `AddMcpServer`.

### UI3-13 Teams tab loads third-party script with no integrity check (low)
- File: `frontend/src/pages/TeamsTab.jsx:15-20`
- What is wrong: the Teams JS library is pulled from a CDN with no `integrity`/`crossorigin`, and a failure falls into the "outside Teams" message, which is misleading when the CDN is merely blocked. The page also hard-codes `JB ELITE ONE` text and `/jb-logo.png` where Login uses the shared logo component.
- Fix: pin with SRI (or bundle `@microsoft/teams-js`), and show "Could not load Teams. Try again" for the load failure.

### UI3-14 Misc tidy-ups (low)
- `components/ui/ExportMenu.jsx:9` and `pages/sales/CustomerChats.jsx` use their own button look beside `Button variant="ghost"`; `components/feed/BookmarkedTags.jsx` shows bookmarks kept per device only (`lib/tagBookmarks.js`), so a person who signs in on a phone sees none of their desktop bookmarks; say so in the tag page tip or save them with the user prefs.
- Native `<select>` overlays remain in `components/feed/PhoneComposer.jsx:35` and `pages/sales/pipeline/Board.jsx:108` (invisible selects over a button, deliberate for phones; Board hard-codes `[&>option]:text-black`, PhoneComposer uses `bg-ink-800`, so option colors differ). Low: share one `MiniSelect`.
- `pages/sales/Connect.jsx:30` height formula uses magic rem values for the viewport; if the top bar height changes, the embed gets a double scrollbar.
- Month inputs (`type="month"`) on Payslips and Payroll reports render the browser's dashes placeholder ("----- --") unstyled on phones (`docs/qa/p27-shots/hr-payslips-light-m.png`); the three stacked filter fields take most of a phone screen before any row. Use a compact filter row or `deck-filters` style sheet.

## Checked and fine
- No `window.confirm` or `window.prompt` left (two `confirm(` hits are the `useConfirm` helper).
- No hard-coded `bg-white` or hex colors in the P26 pages (the only hex is the Microsoft logo). Black text on `bg-jb` is the app's accent convention.
- New overlays (`BloomLaunchers` Engage dialog) call `ScrollLock`; the other P26 screens add no overlay of their own and use `FormDialog`/`AdaptiveSheet`/`useConfirm`.
- Route table: no duplicate `path=` in `App.js`; no unreferenced `.jsx` files by name; `connectRoute`, `fromLegacy` and the `#connect=` forwarder are all still wired.
- Em dashes: none in the audited files.
- Brand names (Deal Room, People Hub, Control Room) come from `lib/brand.js` in the pages checked; `SideList` is the only grouped side list (used by Finance and People Hub); `tabClass`/`TabRow` is used by 16 files.
