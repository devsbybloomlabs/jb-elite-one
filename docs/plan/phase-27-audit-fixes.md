# P27 third audit fixes (2026-12-13)

## P27 security (SEC3-1 to SEC3-16, `docs/qa/p27-security-audit.md`)

Tests: `tests/test_p27_security.py` (one or more per finding). All fixes are code in `backend/` unless noted.

| ID | Outcome | Notes |
|----|---------|-------|
| SEC3-1 | Fixed | `startup_checks.mock_allowed()` (DEMO_LOGIN on and `APP_ENV` not staging/production) gates `oidc.enabled()`, `mock_claims`, `/mock-authorize`; the startup guard refuses `M365_SSO_ENABLED=on` with `M365_MODE=mock` on a hosted server. |
| SEC3-2 | Fixed | The token row stores `tv`; `_authenticate` compares it with the person's `token_version`, so end-all, password change or reset, MFA reset and role changes kill their tokens. Deviation: no separate "tokens revoked" notice in Settings (a revoked token already shows as expired/invalid in the list). |
| SEC3-3 | Fixed | `POST /mcp-tokens` needs a step-up with purpose `mcp_token` (428 without, claimed single use), write tokens max 90 days, owner gets an urgent in-app notification. Frontend `ConnectedApps.jsx` calls `confirmItsYou`. Deviation: no email (mail goes through the shared mailbox adapter; the in-app notification plus push is the notice). |
| SEC3-4 | Fixed | `MCP_DENY` (finance and HR writes, PO send/receive/invoice, Microsoft 365 writes) plus `MCP_MESSAGE_SENDS` (customer WhatsApp, reply email, quotation send, payment reminder) which need a token made with "may send messages" (`messages: true`). Rate limit counts every batch member (Mongo counter `mcp_rate`, shared across workers), batch max 5, body max 256 KB, `Idempotency-Key` derived from token, JSON-RPC id and arguments for writes. JB AI `DENY` extended (attendance writes, hire, m365 me/link/calendar/sharepoint, hr manager writes, knowledge approve). Results of customer-text routes carry an "Untrusted content" block and `_meta.untrustedContent`. |
| SEC3-5 | Fixed | Per-server module in the policy (`module`, default `admin` for custom servers, `ai` for the two built-in ones); `is_write` is a read only when an admin forced read or the name is a lookup AND the server says read-only; replies capped at 1 MB and 30 s; descriptions stripped of control characters. Deviation: the built-in Connect and Microsoft 365 servers keep `ai` as their default module (an admin can raise it); roles for a server are modules, not a role list. |
| SEC3-6 | Fixed | Personal entities (leave, payroll, expense...) never go to a channel (`PERSONAL_ENTITIES`, `leave`/`payroll` removed from `ENTITY_MODULE`); the channel address is the secret setting `TEAMS_CHANNEL_<MODULE>_WEBHOOK` on the Teams card (encrypted, masked), the rule refuses `webhook_url`, and old rule values move to the settings at seed. |
| SEC3-7 | Fixed | `connect_events.sig_key` (SHA-256 of timestamp plus raw body) is unique; a missing delivery header derives a stable id from it. |
| SEC3-8 | Fixed | Dev webhook secrets, Teams clientState default and the unsigned mock bot need `mock_allowed()`. |
| SEC3-9 | Fixed (partly) | `settings_store.check_url` (https and public host) on every `kind="url"` save unless on a demo server; the Connect adapter checks https and public before each call; MCP live URLs need https. Not done: pinning the resolved IP against DNS rebinding (needs a custom httpx transport). |
| SEC3-10 | Fixed (a to c) | (a) in-memory failure limiter `core/ratelimit.py` on the bot, Teams SSO and Connect webhook, plus a one-minute backoff on unknown signing key ids. (b) `serviceUrl` must be an https Bot Framework host, the token must carry it, and it must match. (c) ids from card or payload data are type-checked. Not done: (d) approve and reject from Teams cards still skip the web undo window and money-approval step-up (a product decision; the card already respects `can_decide`). |
| SEC3-11 | Fixed (a to f) | Login binds to the browser: `/start?cv=<sha256 of a sessionStorage secret>`, `/exchange` needs the secret, so a link started elsewhere or a leaked code is useless (replaces the cookie idea: the app and API can be different origins and CORS sends no credentials). The code travels in the URL fragment, errors are short codes mapped in `lib/msErrors.js`. Identity: verified email (`xms_edov`), UPN or preferred username, guests never match by address. Localhost origins only on demo servers. Teams SSO needs `scp=access_as_user` and a known `azp`; bare client id audience dropped; one message for unlinked/unknown. Not done: the `uti` replay cache (Teams hands the same token to a reloaded tab for up to an hour, so it would break reloads). |
| SEC3-12 | Fixed | Chat stories use `visibility="team"` and a 200 character excerpt. |
| SEC3-13 | Fixed | `activity/team.py::_file` checks export permission on any module, writes `data.exported` with the row count, and `safe_text`s the header labels. |
| SEC3-14 | Fixed | `audit.VIA` context var (set by `core/auth._load` on `mcp_` sessions) adds `meta.via = mcp:<token id>` to every audit row and request row; `mcp.call` rows list the path ids; body cap and Mongo rate counter as under SEC3-4. |
| SEC3-15 | Fixed (partly) | Link list re-runs `may_open` per file row (older rows without `file_id` of personal kinds are hidden from everyone but the saver); uploads keep real `size` and `sha256`, verified on read; Graph addresses validated and encoded (`graph.user_path`). Not done: queueing calendar sync out of the itinerary request, and a separate Entra app for the bot and sign-in (operational advice, noted for the tenant set-up). |
| SEC3-16 | Fixed | Teams JS loads with SRI and `crossOrigin`; the API sends `frame-ancestors 'none'`; runbook step 6.8 gives the host header to set (static host is not in this repo); `?mock_email=` ignored in production builds. |

Cleanup: the two auditor test tasks (`tsk_95a5a6b0dc7e5508`, `tsk_2236b5d2ef94edf4`) were deleted from the dev DB `jb_elite`.

## P27 UI/UX (UI3-1 to UI3-14, `docs/qa/p27-ui-audit.md`)

Checked headless in light and dark at 1440 and 390 px where the screen is reachable on the dev servers (Chats, Manager screens, Connect, People Hub nav, month fields, lost reason; the Linked Microsoft card with a mocked `/m365/me`). Frontend Jest: 86 passed (a new glossary key test). API: `tests/test_p27_ui.py`.

| ID | Outcome | Notes |
|----|---------|-------|
| UI3-1 | Fixed | `CustomerChats` sets `scrollTop` on its own log box only; the page no longer moves. |
| UI3-2 | Fixed | `lib/api.js` `downloadBlob(path, params, fallbackName, opts)` (header auth, names from Content-Disposition, plain failure toast) and `saveBlob` replace `downloadFile`, `downloadExport`'s body and the ten hand-rolled copies (including the raw `fetch` ones in Statutory and TaxForms). `components/ui/ExportButtons.jsx` (CSV then Excel) replaces `ExportMenu` and the per-screen groups (DataTable, Team, Report Grid, Forecast, Reports, Incentives, Statutory). Client-built CSVs (Day check, payslip) use `saveBlob`. Deviation: the audit suggested Excel first; DataTable's order (CSV, Excel) was kept as asked. |
| UI3-3 | Fixed | Manager tab rows use `TabRow`/`tabClass`; Expense claims page through `usePagedApi` (the claims list gained `skip`); PayslipForm shows a skeleton; the dead `payCols` parameter is gone. |
| UI3-4 | Fixed | `account/kit.jsx` exports `Section`, `Row` (new `action` slot) and `Toggle` (optional icon and note); the Microsoft card uses them; one `MicrosoftLogo`; route index rows for Linked Microsoft account, Connected apps and the loss report. |
| UI3-5 | Fixed | The Deal Room Connect tab is the one entry (the header button is gone, `admin.spec.js` updated); the Connect page drops its own title for the embed's bar (an sr-only h1 and an info tip stay); the embed height is measured, not a magic calc; "Bloom Connect" and "Bloom Engage" everywhere in UI copy, glossary, specs and the backend channel labels. |
| UI3-6 | Fixed | Hit targets on Connected apps; skeletons for Connected apps, MCP tools, Chats, Hr Suspense and TagPage; Connected apps and Chats show the load error with Try again (`Alert` got an `action` slot); an unknown tag says so with a way back. |
| UI3-7 | Fixed | The reasons are real radio inputs (one tab stop, arrows, the browser's own required message) plus a visible "Pick a reason to continue." hint; the hidden input is gone. |
| UI3-8 | Fixed | Shared `Textarea`; notes and long bubbles fold to four lines with Show more; the note label uses the themed amber step. |
| UI3-9 | Fixed | `format.companyToday(back)` (company zone); Team uses it. |
| UI3-10 | Fixed | Four duplicate keys removed from `figures.js`, tips added for Why deals were lost, MCP and Connected apps, and a Jest test fails on a repeated key in any glossary file. Not done: the cross-file overlaps (columns vs figures) are intentional layering. |
| UI3-11 | Fixed | People Hub nav hides Day check (not for non-heads) and Statutory (needs export); the inner group is "Workplace"; on phones `SideList` shows the groups as one row and the open group's pages as a second row (Finance gets the same). |
| UI3-12 | Fixed | Connected apps no longer sits in a closed row inside a section; MCP explained in the intro and glossary; the outline in `AddMcpServer` is gone. |
| UI3-13 | Fixed | Teams JS self-hosted at `public/vendor/MicrosoftTeams-2.31.1.min.js` with SRI (the security work added the same pin; duplicate lines removed); a load failure now says "Could not load Teams" with Try again. Not done: the logo and title still use the plain image (no shared logo component exists). |
| UI3-14 | Fixed | Tag bookmarks are saved to `users.prefs.tag_bookmarks` (`PATCH /auth/me/prefs`, max 20; the old browser list moves over on first read); `OverlaySelect` is the one invisible-select style (PhoneComposer, Board); `MonthInput` (month list and year list) replaces every `type="month"`; ExportMenu is gone. Deviation: the three stacked filter fields on phones were left as they are. |

## P27 flows (FLOW3-1 to FLOW3-19 and R1 to R5, `docs/qa/p27-flow-audit.md`)

Tests: `tests/test_p27_flows.py` (API, mock-only backend); neighbours rerun: `test_p26f_team`, `test_p26_connect`, `test_p26_hr_manager`, `test_expenses`, `test_sales`, `test_portal`, `test_integrations`, `test_p26_m365`, `test_p26_mcp`.

| ID | Outcome | Notes |
|----|---------|-------|
| FLOW3-1 | Fixed | `pipeline.loss_fields` stores `lost_reason` plus a structured `lost_reason_code` on every path (PATCH, `set_stage`, quote lost, deal lost closing quotes). Free text from an API caller is filed as `Other: <text>`. QuoteDetail and the DealSheet update form use the shared `LostReason` picker. The loss report groups on the code; rows without one read "Not recorded" (nothing backfilled). |
| FLOW3-2, R5 | Fixed (PLACEHOLDER) | `expenses/common.visibility`: HR (`hr:view`) also sees claims from approved on (approved, in payroll, reimbursed) in their companies, so People Hub's tab and Expenses are the same list; submitted claims stay with the approval chain. Logged in `docs/CLIENT-BLOCKERS.md`. |
| FLOW3-3 | Fixed | Item dialog sends `active`; `ItemPatch` takes `match`; new `GET /hr/manager/line-codes` feeds a "Matches payslip lines" picker; the false "prefills" hint became "For reference only"; statutory rows say they cannot be deleted. Items stay a report mapping (payroll does not read default amounts). |
| FLOW3-4 | Fixed | `service_engineer` has a Today screen (my jobs, jobs waiting for the report, jobs today) and lands on `/today`; `my_open_jobs` counts through `dispatch.open_jobs`; `itinerary.day_items` adds the day's work orders as `source: work_order`. |
| FLOW3-5 | Fixed | A check may return `skipped`; `run_check` keeps it, health reads Off when the newest row is skipped, never alerts. SSO, calendar and Teams app return skipped when switched off. |
| FLOW3-6 | Fixed | Connect fallback says "not set up yet" when no key is saved and offers a customer search that opens the customer's Chats tab. |
| FLOW3-7 | Fixed | The webhook publishes `connect_message` (Sales viewers in the company); CustomerChats refreshes on it, on `resync`, and polls every 45 s while visible; an amber dot marks unread contacts. |
| FLOW3-8 | Fixed | Portal shows "Closed" for staff-closed quotes (customers cannot decline in the portal). |
| FLOW3-9 | Fixed | The loss report filters on `stage_changed_at`. |
| FLOW3-10 | Fixed | Monitoring lists weekdays up to today with "No record" (not on approved leave; `include_empty=false` opts out), newest first, and the date picker says "Up to 31 days". |
| FLOW3-11 | Fixed | Ranking and monitoring count `visit_checkin` only; the minutes post no longer doubles a visit. |
| FLOW3-12 | Fixed | Register webhook refuses non-public URLs when Connect is live, and in mock mode says nothing was registered (`mode`, `note`; the hub toast follows). |
| FLOW3-13 | Fixed | A reopened deal forgets its reason (and a stage move to Lost always needs a new one); new `POST /quotations/{id}/reopen` re-prices, re-reserves and moves a lost deal back to Quoted; QuoteDetail has a Reopen button. |
| FLOW3-14 | Fixed | One rule: a person may drag a deal back, but not before Quoted while a quotation on it is open (409); automatic paths still never go backwards. |
| FLOW3-15 | Fixed | One stable SharePoint path per document, the earlier link row replaced, quotation save needs `sales:edit`, no module-level enabled cache. |
| FLOW3-16 | Fixed | `connect.sync.schedule_mirror` runs the mirror as a background task; a failure sets `connect_sync` on the deal and a `deal mirror` row in the Connect card's history (never an alert). |
| FLOW3-17 | Fixed | A payslip's reference is run number plus employee number. |
| FLOW3-18 | Fixed | Report Grid keeps 0 and says "Showing the newest 500" when capped (`capped`, `limit`). |
| FLOW3-19 | Fixed (partly) | Revoked or expired for over 30 days drop out of both token lists; a daily job warns the owner 7 days before expiry; the cap of 10 active tokens was already in place. |
| FLOW3-R1 | Fixed | One embed page (Deal Room > Connect) plus the customer Chats tab; Spotlight Inbound links to it; the pipeline button went with UI3-5; "Open in Connect" on a deal lands on Chats. |
| FLOW3-R2 | Fixed | Connect's Deals and Tasks tabs and search entries are gone (old links land on Chats). |
| FLOW3-R3 | Fixed (partly) | One "Bloom Connect" hub card (holds the page address; the "page" card is gone); Microsoft SSO, calendar, SharePoint, Teams app and Teams show only their own fields, the tenant, client ID and secret live on the mail card (same setting names). The Microsoft 365 and Bloom Connect MCP cards were left as they are. |
| FLOW3-R4 | Fixed | Matrix has its own export (`/activity/matrix/export`); Day check is `/team/day-check` (old `/day-check` redirects), sidebar and search point there. The People Hub nav entry still links `/day-check` and follows the redirect (UI work owns that nav). |
