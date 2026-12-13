# P26 Bloom Connect, Microsoft 365, Squadzip and Manager.io fidelity (2026-12-13)

Ask (Angelo, 2026-12-13): Squadzip-accurate screens and flows; People Hub accurate to Manager.io; Bloom Connect fully
connected (API and MCP) with a Sales button that opens an embedded Connect page; JB Elite One fully integrated with
Microsoft Teams and Microsoft 365 (API and MCP). Everything added seamlessly and tastefully.

Decisions (answers 2026-12-13):
- Squadzip: re-audit against `docs/research/squadzip/` and public material online (app store screenshots, help docs, videos).
- People Hub: Manager.io shell plus JB extras (same grouped side list as Treasury).
- Bloom Connect: build against the real docs at https://docs.connect.bybloomlabs.com/ (copies of the API pages in
  `docs/research/bloom-connect-docs/`). REST `https://api.connect.bybloomlabs.com/v1` (header `X-API-Key`), webhooks
  (`POST /webhooks` subscriptions, signing secret), official MCP server `https://mcp.connect.bybloomlabs.com/mcp`
  (streamable HTTP, `X-API-Key`). Mock adapter until JB Elite's Connect key arrives.
- Microsoft 365: Teams app (tab + bot), Entra SSO + Outlook, SharePoint/OneDrive files, MCP both ways.
- Iteration rule: visuals and working flows first; no new Playwright specs or help guides until Angelo approves
  (API tests for new backend routes are fine). Everything runs on mock adapters by default; `M365_MODE=mock` and
  `BLOOM_CONNECT_MODE=mock` never touch the network.

## Phases

### P26A Bloom Connect page in the Deal Room
- [ ] `/sales/connect` page: full-height BloomEmbed of Connect (skeleton, refused-frame fallback, Open in new tab),
      sub-paths for Chats, Contacts, Deals, Tasks; the Deal Room "Bloom Connect" button goes there (no more modal).
- [ ] Deep links: customer page and deal sheet "Open in Connect" land on that contact's chat.
- [ ] Search entries and brand/glossary entries.

### P26B Bloom Connect API (live adapter + sync)
- [ ] `integrations/bloom_connect/` client (mock + live) over the v1 API: contacts, send message, messages and chat
      sessions, notes, deals and pipelines, tasks, appointments, analytics (credits, AI cost), webhooks.
- [ ] Integrations hub card: API key, Test, auto-register the webhook subscription and store its signing secret.
- [ ] Webhook receiver for Connect events (Contact Created, New Message, Human Alerted, Task Created/Completed,
      Appointment Booked, Credits Spent/Low Credit Balance, Daily Summary Created) into leads, customer Stories,
      tasks, notifications and the credit meter.
- [ ] JB to Connect: customer contacts push, WhatsApp/message from the customer page (Chats tab with the thread and a
      reply box), notes from visits, deal stage mirror (JB pipeline is the source of truth).

### P26C MCP both ways
- [x] MCP client for JB AI (`app/ai/mcp/`): configured servers (Bloom Connect, Microsoft 365) in the hub; their tools
      join the agent catalog, reads run, writes go through the confirm card; DENY still applies.
- [x] JB Elite One MCP server (`/api/mcp`, streamable HTTP): per-user personal access tokens (Account > Settings),
      tools built from the agent catalog, same RBAC and DENY, every call audited; ready for Connect's bot
      ("Connect MCP servers to your bot"), Copilot Studio / Teams agents and Claude.

### P26D Microsoft 365 and Teams
- [x] Sign in with Microsoft (Entra ID OIDC, auth code + PKCE; links to the user with the same email; MFA rules hold).
- [x] Outlook: itinerary entries and visits sync to the person's calendar; mail sends as the user where allowed.
- [x] SharePoint/OneDrive: file storage adapter (`FILES_BACKEND=gridfs|sharepoint`) and "Save to SharePoint" on documents.
- [x] Teams app package (`teams-app/manifest.json`, icons, zip script): personal tab (JB Elite One with Teams SSO),
      bot (approvals and alerts as Adaptive Cards, Approve/Reject from Teams), channel notifications per module.
- [x] Integrations hub cards and setup steps for each; mock paths for demos.
- Built 2026-12-13 on mock (Graph paths unproven until a tenant): `modules/m365/` (sso, calendar_sync, sharepoint, teams, cards, rules), `integrations/m365/` (oidc, calendar, sharepoint, bot, teams_app), hub cards in `integrations/registrations_m365.py`, `teams-app/`, tests `tests/test_p26_m365.py`.
- Not built: delegated-permission calendar route (app permission only), Undo window on Teams approvals, quote/invoice/report PDFs other than quotations in Save to SharePoint (uploaded files of any module work).

### P26E People Hub in Manager.io's shape
- [x] Grouped side list like Treasury: Employees, Payslips, Payslip Earnings Items, Payslip Deduction Items,
      Payslip Contribution Items, Expense Claims, Payroll reports; JB extras (Attendance, Leave, Overtime, Day check,
      Geofences, Recruitment, Skills, Assets, Statutory, Parallel run) in their own group.
- [x] Manager's forms: payslip with earnings/deductions/contributions lines, employee form, item lists with totals.

### P26F Squadzip fidelity
Research: `docs/research/squadzip/SPEC.md` section 7 (online research 2026-12-13). The app already matches most of
Squadzip's anatomy (Home tiles, clock card, itinerary, composer, templates with recents and search, story cards with
place and accuracy, tag pages, task score card, offline posting, required photo and remarks).

Ranked gaps (most felt by staff who know Squadzip first):
1. [x] Home shortcut row order and words: Templates, Task, Event, Expense Report, Attendance (was Task, Event, Expenses, Templates; no Attendance).
2. [x] Template sheet on Home: search box and "Recently used" first (the Templates page had it, the sheet did not).
3. [x] Tag page header: type icon, "(ziptag)", created by and at, bookmark; "What's happening?" composer that starts with the #tag; Filter feed row.
4. [x] Bookmarked ziptags (Squadzip 15.0.5): star on the tag page, chip row above the feed (kept per person on this device).
5. [x] Ranking dashboard: points per key activity per person (higher for proposals and orders than visits) as a manager view, plus the Sales x Activity matrix (target achievement vs activity points). Needs a PLACEHOLDER points rule and a `/activity/ranking` endpoint.
6. [x] Report Grid (Squadzip 18.0): the posts of one template as a table with a column per field, XLS export.
7. [x] Monitoring sheet: planned itinerary vs actual activity per person and day (Day check has the plan; add an export).
8. [x] "Tagged: X and N others" compaction on story headers (JB shows each person tag as a link).
9. [x] Quicktags in comments (type # or @ in a reply to pick; the composer has it, comments do not).
10. [x] Reason for loss prompt when a deal is marked lost, and a loss report (Deal Room is owned by the Bloom Connect agent; backend field may exist, check first).
12. [x] Mobile Today tab shortcut row (Itinerary, Event, Expense Report; no Task screen in the app yet, templates are the composer chips).
11. [ ] Image editing (crop, draw) and Ink on photos: skipped, not cheap (needs a canvas editor on web and native).

## Enhancements proposed
- Connect's AI bot answers customer WhatsApp questions (order status, ticket status, quote status) through the JB
  Elite One MCP server, scoped to that customer.
- Connect conversations become customer Stories, so the account history is one timeline.
- Approvals in Teams with the same Undo window as the Sign-off Desk.
- Morning brief posted to the person's Teams chat.
