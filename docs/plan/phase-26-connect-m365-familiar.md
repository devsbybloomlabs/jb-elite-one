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
- [ ] MCP client for JB AI (`app/ai/mcp/`): configured servers (Bloom Connect, Microsoft 365) in the hub; their tools
      join the agent catalog, reads run, writes go through the confirm card; DENY still applies.
- [ ] JB Elite One MCP server (`/api/mcp`, streamable HTTP): per-user personal access tokens (Account > Settings),
      tools built from the agent catalog, same RBAC and DENY, every call audited; ready for Connect's bot
      ("Connect MCP servers to your bot"), Copilot Studio / Teams agents and Claude.

### P26D Microsoft 365 and Teams
- [ ] Sign in with Microsoft (Entra ID OIDC, auth code + PKCE; links to the user with the same email; MFA rules hold).
- [ ] Outlook: itinerary entries and visits sync to the person's calendar; mail sends as the user where allowed.
- [ ] SharePoint/OneDrive: file storage adapter (`FILES_BACKEND=gridfs|sharepoint`) and "Save to SharePoint" on documents.
- [ ] Teams app package (`teams-app/manifest.json`, icons, zip script): personal tab (JB Elite One with Teams SSO),
      bot (approvals and alerts as Adaptive Cards, Approve/Reject from Teams), channel notifications per module.
- [ ] Integrations hub cards and setup steps for each; mock paths for demos.

### P26E People Hub in Manager.io's shape
- [ ] Grouped side list like Treasury: Employees, Payslips, Payslip Earnings Items, Payslip Deduction Items,
      Payslip Contribution Items, Expense Claims, Payroll reports; JB extras (Attendance, Leave, Overtime, Day check,
      Geofences, Recruitment, Skills, Assets, Statutory, Parallel run) in their own group.
- [ ] Manager's forms: payslip with earnings/deductions/contributions lines, employee form, item lists with totals.

### P26F Squadzip fidelity
- [ ] Gap list from the research plus public material, then close the gaps on web and mobile (Home feed, itinerary,
      clock-in, tasks, templates, stories, pipeline, ziptags, reports).

## Enhancements proposed
- Connect's AI bot answers customer WhatsApp questions (order status, ticket status, quote status) through the JB
  Elite One MCP server, scoped to that customer.
- Connect conversations become customer Stories, so the account history is one timeline.
- Approvals in Teams with the same Undo window as the Sign-off Desk.
- Morning brief posted to the person's Teams chat.
