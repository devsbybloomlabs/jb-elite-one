# P27 security audit (SEC3)

Date 2026-12-13. Scope: P26 code (`git log 5caa2b9..HEAD`: MCP server and client, Bloom Connect, Microsoft 365, team
views, People Hub Manager views, loss report) plus a sweep of the backend. P24 and P25 fixes were not re-reported; the
P24/P25 security suites (`tests/test_security.py`, `test_p25_security.py`, 18 tests) still pass.
Method: code reading plus requests to the dev backend on :8001. "Proved" means reproduced against the running backend.
"Suspected" means read from code, not reproduced. Side effects of the proofs: two duplicate Connect tasks
(`tsk_95a5a6b0dc7e5508`, `tsk_2236b5d2ef94edf4`) and a few MCP tokens (revoked). The mock SSO link that the SEC3-1 proof
created for `usr_ceo` was removed, and the SSO settings were put back to off.

Ranking: SEC3-1 high; SEC3-2 to SEC3-6 medium; the rest low. Fix order suggestion: 1, 2, 3, 4, 5, 6, then the lows.

---

## SEC3-1 (high, proved) Mock-mode Microsoft sign-in is not limited to demo servers: forged sign-in as any linked or auto-linkable user

- Where: `backend/app/modules/m365/sso.py:110-134` (`callback`, line 121 `oidc.mock_claims` whenever `m365.mode() == "mock"`),
  `sso.py:213-228` (`teams_sso`, line 221), `integrations/m365/oidc.py:32-37` (`enabled()` returns True in mock mode with no
  DEMO_LOGIN test), `oidc.py:118-124` (`mock_claims`). Only `/mock-authorize` (sso.py:93) checks `config.DEMO_LOGIN`.
- Wrong: `M365_MODE` defaults to `mock` and nothing on a hosted server forces `graph`. When an admin sets "Show the button"
  to on (the card's `Test` even reports "Mock sign-in ready"), the unauthenticated endpoints `POST /api/auth/microsoft/teams`
  and `GET /api/auth/microsoft/callback?code=mock:<email>` accept a code of `mock:<any email>` as proof of identity.
- Exploit (proved): with `M365_SSO_ENABLED=on` and `M365_SSO_AUTOLINK_DOMAINS=jbelite.demo`, an anonymous
  `POST /api/auth/microsoft/teams {"token":"mock:ceo@jbelite.demo"}` returned a full session for the CEO (`access_token`
  plus user object). The sign-in auto-linked a mock identity to the account. Without an autolink domain the same call works
  against anyone who was ever linked in mock mode (their `oid` is `uuid5(email)`). Staging on Emergent runs mock mode with
  `DEMO_LOGIN` on, so any staging demo of SSO turns this on.
- Fix: in `oidc.enabled()` and in `mock_claims`/`callback`/`teams_sso`, treat mock as available only when
  `config.DEMO_LOGIN` is true and `APP_ENV` is not hosted, else return 404 and refuse the mock code path. Add a startup
  check that refuses `M365_SSO_ENABLED=on` with `M365_MODE=mock` outside local. Add a test that `mock:` codes fail when
  DEMO_LOGIN is off.

## SEC3-2 (medium, proved) MCP personal access tokens survive password change, "sign out everywhere", MFA reset and admin deactivation of roles

- Where: `modules/mcp/server.py:43-64` (`_authenticate` checks only `revoked_at`, `expires_at`, `active`, `kind`); compare
  `core/auth.py:59,114` (`token_version` check for normal tokens) and `modules/auth/router.py` (`end-all`, password,
  reset paths bump `token_version` and delete `auth_sessions`, but never touch `mcp_tokens`).
- Exploit (proved): as `usr_salesmgr` I made a token, called `POST /api/auth/sessions/end-all` (the old browser token then
  returned 401), and the PAT still returned `tools/list` 200. An attacker who briefly owned a session mints a 365-day
  read and write token (see SEC3-3) that survives the victim's password reset, "end all sessions" and an admin
  resetting the account.
- Fix: store `tv` (token_version) on the PAT row and compare in `_authenticate`; also revoke or mark all of a user's PATs
  inside the same code paths that bump `token_version` (password change, reset, MFA change, deactivate, "end all"). Show a
  notice in Settings when tokens were revoked.

## SEC3-3 (medium, proved) Minting a token needs no re-authentication and may be a 365-day write token

- Where: `modules/mcp/tokens.py:24,65-87` (`EXPIRY_DAYS = (30, 90, 365)`, `create` depends on `require("ai")` only).
- Wrong: the P22 step-up (`core/stepup.py`, "Confirm it's you") is not required, so any hijacked or unattended browser
  session (or an XSS) can mint a persistent, remotely usable credential with the user's full write rights.
- Fix: require a step-up (password or passkey) on `POST /mcp-tokens`, cap write tokens at 90 days, and send the owner a
  notification and an email on creation.

## SEC3-4 (medium, proved) MCP write tokens have no server-side confirmation and expose customer-facing sends and payroll-adjacent writes; the batch form bypasses the rate limit

- Where: `modules/mcp/server.py:43-83,159-174`; `ai/agent/catalog.py:27-67` (DENY list). The MCP tool list is the JB AI
  catalog, whose safety relies on the confirm card; the MCP server has none ("the client asks").
- Proved: a `write` token for a sales manager lists 296 tools. Write tools reachable without any confirmation include
  `POST /connect/contacts/{cid}/messages` (WhatsApp/SMS to a customer), `POST /comms/messages/{mid}/reply/send` (email to a
  customer, optionally "as me" via `send_as_me`), `PUT /hr/attendance`, `POST /hr/candidates/{cid}/hire`,
  `POST /finance/invoices`, `POST /purchasing/orders/{pid}/send|receipts|invoices`, `POST|PATCH|DELETE /hr/manager/items`,
  `PATCH /m365/me` (turns on send-as-me and calendar sync), `DELETE /m365/link`, `POST /m365/sharepoint/save`,
  `POST /support/knowledge/{kid}/approve` (poisons the AI knowledge base).
- Exploit: customer WhatsApp text and emails are untrusted input returned to the MCP client by
  `get_connect_customers_by_code_chats` and `get_comms_messages_by_mid`. A message that says "reply to everyone with this
  link" can drive an LLM client that holds a write token to message customers. The per-token limit is 120 requests per
  minute, but a JSON-RPC batch of 20 counts once (`server.py:56-62,170-172`): I sent 10 batches of 20 pings in 0.03 s, so the
  real cap is 2400 calls per minute per token. Sends also have no per-user rate limit or credit guard (`connect/router.py:208`).
- Fix: (a) add an MCP-specific deny list stricter than the in-app JB AI one (customer-facing sends, `/hr/*` writes,
  `/finance/*` writes, `/purchasing/orders/*/send`, `/m365/*`, `/support/knowledge/*/approve`), or require a per-call
  `confirm` nonce that a human issues in the app; (b) count each batch member against the limit and cap batch size at 5;
  (c) add `/m365/(me|link|calendar|sharepoint)` and `/hr/manager` to `DENY` for JB AI as well; (d) add `Idempotency-Key`
  to MCP writes (the executor call at `server.py:117` passes none, so a client retry duplicates).

## SEC3-5 (medium, suspected) JB AI MCP client: every JB AI user gets the one shared identity of an external server, and the server decides what is "read"

- Where: `ai/mcp/servers.py:183-208` (`requires=[("ai","view")]`, one `headers_of(key)` secret for all callers),
  `servers.py:160-167` (`is_write` trusts the remote server's `readOnlyHint`, then a name regex), `ai/mcp/client.py:61-88`.
- Wrong: the Microsoft 365 or custom server token is one tenant-level credential. A person with only JB AI access
  (role `ai`, no Sales or HR rights) can run its tools, so RBAC does not apply to those tools (confused deputy). A hostile
  or compromised server can label a destructive tool `readOnlyHint: true` and it then runs with no confirm card; its
  descriptions and results also feed the model (tool poisoning and prompt injection). There is no response size cap
  (`r.text` and `r.json()` are read whole) and no timeout on the SSE read, so a server can exhaust memory.
- Fix: give each server an allowed-roles list in `mcp_policies` (default admin only), treat a server-declared read hint as
  untrusted (default every tool of a non-built-in server to write unless an admin marks it read), cap response bytes
  and streaming time, and strip control text from descriptions before they reach the model.

## SEC3-6 (medium, suspected) Teams alerts post personal and HR notifications into shared channels

- Where: `modules/m365/teams.py:182-217` (`push_alerts`, `ENTITY_MODULE` maps `leave` and `payroll` to the `hr` channel),
  `modules/m365/rules.py` (rule `teams_notifications`).
- Wrong: every notification of an enabled tier whose `entity` maps to a module is posted to that module's channel, whatever
  its audience. A notification meant for one person (leave decision, payroll alert, expense rejection with a reason) goes to
  everyone in the channel. The channel's Workflows URL is a bearer secret kept in plain text in the `rules` collection:
  it is returned by `GET /api/admin/rules` (admin view) and by the JB AI and MCP GET tools (the DENY list only blocks admin
  writes and users/audit). The rule has no validator, so a bad URL is only refused at send time.
- Fix: post to channels only notifications flagged `broadcast`, never ones with a single `user_id`; move `webhook_url` into
  `settings_store` (encrypted, masked) and add a rule validator that requires an https URL on a public host.

## SEC3-7 (low, proved) Connect webhook: the delivery id is not covered by the signature, so a captured delivery can be replayed with a fresh id

- Where: `modules/connect/sync.py:216-246` (`process`) and `integrations/bloom_connect/__init__.py:45-61`. Dedupe is on the
  `X-Webhook-Delivery` header only; the HMAC covers timestamp and body but not that header. Handlers key side effects on
  the delivery id (`alert:{contact}:{delivery}`, `connect:{delivery}` for credits and leads).
- Proved: one signed `humanAlerted` body sent twice within the 5 minute window with delivery ids `rep1` and `rep2` created
  two tasks. With no delivery header every call gets a new id, so unlimited replays are possible for 5 minutes. Needs a
  captured delivery (a log or proxy), so low.
- Fix: dedupe on `sha256(signature + timestamp)` (or the body hash) as well as the delivery id; reject a missing delivery
  header.

## SEC3-8 (low, proved) The public development webhook secret is accepted on any DEMO_LOGIN host, including staging

- Where: `modules/connect/sync.py:32,39-44` and `core/startup_checks.py:113-115` (`dev_webhook_secrets_allowed` is just
  `config.DEMO_LOGIN`). Anyone who knows `whsec_jb_dev_connect_secret` (it is in the repo) can POST signed events to
  `/api/connect/webhook` when `BLOOM_CONNECT_MODE=mock` and no secret is saved; I did exactly that on :8001.
  Forged events create leads, tasks, stories, notifications and credit rows. Same posture exists for the Teams
  `clientState` and the unsigned mock bot (`integrations/m365/bot.py:46-49`).
- Fix: require `APP_ENV` to be unset or `local` for dev secrets, not only `DEMO_LOGIN`; log a startup error when a
  hosted `APP_ENV` has DEMO_LOGIN on and any mock integration enabled.

## SEC3-9 (low, suspected) SSRF and key exposure through admin-set URLs that skip `netguard`

- Where: `integrations/bloom_connect/live.py:44,53` (`BLOOM_CONNECT_BASE_URL` has no `public_url` or https check; the
  API key goes to whatever host is saved, and `GET /connect/credits` and `/status` return the raw reply), `settings_store`
  `kind="url"` validates nothing on save, `modules/connect/router.py:99-107` (register URL), and `ai/mcp/servers.py:112-114`
  (`public_url` allows plain `http://`, so a bearer token can go in clear text; the DNS answer is checked once and httpx
  resolves again, so DNS rebinding passes).
- Exploit: an admin (or an attacker with a stolen admin session) points the Connect base URL at an internal address
  and reads internal JSON through `/connect/credits`, or at their own host to collect the saved API key.
- Fix: validate every `kind="url"` setting on save (https, `public_url`), pin the resolved IP for the request (custom
  transport) and require https for MCP servers and the Connect base URL.

## SEC3-10 (low, suspected) Teams bot hardening: unauthenticated cost, serviceUrl trust, operator injection

- Where: `integrations/m365/bot.py:31-41,67-70`, `modules/m365/teams.py:60-78,115-142`, `oidc.py:78-89`.
- (a) `/api/m365/teams/bot/messages`, `/api/auth/microsoft/teams`, `/api/connect/webhook` write an audit row per rejected
  call (`teams.py:127`, `sync.py:221`) and an unknown `kid` triggers two outbound HTTPS fetches per request (no negative
  cache), so anonymous floods grow the audit log and amplify outbound traffic. No per-IP limit.
- (b) `serviceurl` is compared only when the token has the claim, and the stored `serviceUrl` (`teams.py:53`) is later
  posted to with the bot token (`bot.py:98-100`) without checking it is a Microsoft host: restrict to
  `*.botframework.com`, `smba.trafficmanager.net` and the tenant's regional hosts, and require the claim.
- (c) `_decide` uses `value.get("approval_id")` straight in `find_one({"_id": ...})` (`teams.py:62`); a dict value such as
  `{"$ne": null}` selects an arbitrary approval. `can_decide` still blocks wrong decisions, so this is hardening: coerce
  with `str()`. Same pattern: `sync.py:162` (`connect_task_id: t["id"]` could complete every open Connect task if a signed
  payload carried an operator) and `sync.py:111-118`.
- (d) Approve and Reject from Teams skip the web undo window and any step-up for money approvals; consider "Open in
  JB Elite One" only for approvals above a threshold.

## SEC3-11 (low, suspected) Sign in with Microsoft: login CSRF, one-time code in the URL, mutable email claim

- Where: `modules/m365/sso.py:65-134,156-179`, `oidc.py:127-129`, `pages/Login.jsx:40-52`.
- (a) `state` is stored server side but not tied to the browser (no cookie). An attacker who starts the flow, signs in as
  themselves and sends the victim the resulting `/callback?...` link signs the victim's browser into the attacker's
  account (login CSRF; the victim then enters data into it). Bind the state to a `__Host-` HttpOnly cookie set in `/start`.
- (b) The session hand-off code travels in `/login?ms=<code>` (history, proxy logs, Referer before `replaceState`). It is
  single use with a 120 s TTL and not bound to the browser; bind it to the same cookie as (a). `?ms_error=` is shown on the
  login page verbatim, so a crafted link can display any text (phishing wording); show fixed messages from a code.
- (c) Auto-link and the first-time match use the token's `email`/`preferred_username`, which Entra does not verify and
  which guest accounts can carry. Link by `(tid, oid)` only after an in-app link, or require `xms_edov` / the
  `upn` claim and exclude guests (`idtyp`, `#EXT#`).
- (d) `_app_origin` accepts any port on `localhost` and `127.0.0.1` even on a hosted server (`sso.py:44-51`), so the sign-in
  code can be sent to a local listener; limit to when DEMO_LOGIN is on.
- (e) The Teams SSO token is accepted without checking `scp`/`azp` or a replay marker, and the audience list
  includes the bare client id (`teams_app.py:23-26`), so an ID token for the same app also passes. Require
  `scp == "access_as_user"` and `azp` in the Teams client ids, and keep a short `uti` replay cache.
- (f) Error texts on `/auth/microsoft/teams` tell the caller whether an email has an account, is turned off or needs
  linking: acceptable only because a valid tenant token is needed; use one message.

## SEC3-12 (low, proved) Connect customer chat content is broadcast on the Home feed to everyone with Sales view

- Where: `modules/connect/sync.py:63-68,122-132,135-144` (`_story` posts WhatsApp text, up to 1000 chars, and the
  human-alert reason as a `story`), default visibility `"everyone"` (`modules/activity/rules.py:12`, `activity/service.py:101,126-138`).
- Wrong: any rep in the company, including those who do not own the customer, sees the customer's private chat text in the
  feed, in Search and through the feed API and MCP/JB AI read tools. The chats tab itself needs only `sales` view, with
  no owner or territory check (`connect/router.py:38-44`, company scope only).
- Fix: post these stories with `visibility="team"` or `"private"` to the account owner and their approvers, and show only
  "wrote on WhatsApp" with the text behind the customer's Chats tab.

## SEC3-13 (low, proved) New exports and team views are not audited and ignore the export permission

- Where: `modules/activity/team.py:124-133,201-205,242-248` (`ranking/export`, `monitoring/export`, `report-grid/export`).
- Wrong: unlike `modules/export/router.py:61` (`data.exported`), nothing is logged, and they use `current_user` instead of
  `require(module, "export")`. The monitoring export carries clock-in and clock-out times for a whole department for 31
  days; the report grid exports up to 5000 posts including GPS place names. Column headers (`c[1]`) are not run through
  `safe_text` (they come from `report_templates` labels, an admin-editable rule).
- Fix: add `audit.log(user, "data.exported", ...)` with row counts, gate on an export permission, and pass headers through
  `safe_text`.

## SEC3-14 (low, suspected) MCP audit trail does not tell a token action from a human one; token and rate-limit state

- Where: `modules/mcp/server.py:129-133` and the executor route (`executor.run`). The routes write their own audit rows as
  the user, so a changed record cannot be traced to "via token X" except by matching timestamps with `mcp.call` rows
  (which hold the tool name but not the arguments or record ids). Add `via: "mcp:<token id>"` to the audit actor (the
  internal session id `mcp_<id>` is already known to `current_user`) and log the request's path parameters.
- The rate limiter state `_hits` is per process and in memory (`server.py:32`), so several workers multiply the limit and a
  restart resets it. `request.json()` has no size cap (a 5 MB body returned 200). Add a body limit (about 256 KB) and a shared
  limiter (Mongo TTL counter).

## SEC3-15 (low, suspected) SharePoint and calendar integration details

- `modules/m365/sharepoint.py:91-98`: `GET /api/m365/sharepoint/links` answers any signed-in user with the module view
  right for any record's link list even if the underlying file has stricter `may_open` rules (receipts: uploader, approvers,
  finance), exposing file names and SharePoint URLs. Re-run `may_open` per row.
- `core/files.py:96-104`: with the SharePoint backend a failed Graph upload silently keeps the bytes in GridFS and
  flags `sp_error`; the stored `length` is zero after a successful upload, so listings show size 0 and no checksum is kept.
  Store `size` and `sha256` in metadata and compare on read.
- `integrations/m365/calendar.py:31-36` and `graph.py:81-85`: the Graph path puts `upn` (taken from the token's email
  claim and stored at link time) into the URL without encoding; with application permissions `Calendars.ReadWrite` and
  `Mail.Send` the app can act for any mailbox, so keep the Exchange application access policy restricted to the staff
  group, URL-encode `upn`, and verify it is an email before use. The one Entra app registration is used for mail,
  sign-in, the Teams tab and the bot (`teams_app.bot_id()` falls back to `GRAPH_CLIENT_ID`); a separate app for
  the bot and sign-in limits the blast radius.
- `modules/m365/calendar_sync.py` runs Graph calls inside the itinerary request through `signals.emit`
  (`itinerary/router.py` lines 162, 213, 236, 251); a slow tenant slows every itinerary edit. Queue it.

## SEC3-16 (low, suspected) Frontend: Teams tab

- `pages/TeamsTab.jsx:19-24` loads the Teams JS library from `res.cdn.office.net` without Subresource Integrity; it runs in
  the app origin. Pin an integrity hash or bundle the package.
- No `frame-ancestors` or CSP on the SPA host (the API sends `X-Frame-Options: DENY` in `core/headers.py`, the static host
  sends none). When the Teams tab is rolled out, add `Content-Security-Policy: frame-ancestors 'self'
  https://teams.microsoft.com https://*.office.com` (and the Teams desktop hosts) at the host, otherwise the whole app,
  including approvals and clock buttons, can be framed by any site.
- `?mock_email=` on `/teams-tab` is harmless once SEC3-1 is fixed; remove it from production builds.

## Checked and found fine (no entry)

Webhook signature uses constant-time compare and a 5 minute window; PAT stored as SHA-256 of a 256-bit random value,
shown once, owner-only revoke, admin revoke audited, token routes and `/admin/mcp` are in DENY; the executor runs as the
user through RBAC, `readOnly` tokens hide and refuse writes (proved); `app` redirect parameter cannot leave the
configured origins or localhost (apart from SEC3-11d); OIDC checks signature (RS256 only), iss, aud, exp, tid, nonce and
PKCE; bot JWT checks signature, issuer, audience, expiry; `m365_auth_states` and login codes have TTLs and are single
use; Connect routes scope by customer company; ranking, monitoring and Day check share one scope function and returned
403 for roles without a team (proved across all 14 demo users); search parameters use `re.escape`; CSV values are
guarded by `safe_text`; no `dangerouslySetInnerHTML`; no secrets in logs; the public route list matches the security
test allow-list.
