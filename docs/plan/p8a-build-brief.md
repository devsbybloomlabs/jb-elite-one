# P8a build brief (Customer portal + Marketing)

Read first: `CLAUDE.md` (project facts, traps, module rules), `docs/architecture.md`, the checklist in
`docs/plan/phase-08a-portal-marketing.md`, and this brief. Scope (Annex B-1):

| ID | Feature | Scope text |
|---|---|---|
| CSX-01 | Customer portal | JB Elite-branded portal for customers; not open to the public |
| CSX-02 | Access by email domain | Logins granted by company email domain, so every user from an approved customer domain can be given access |
| CSX-03 | Hierarchy inside each customer | Pricing and RFQs visible only to the customer's purchasing and top management; machine and technical data only to its engineers |
| CSX-04 | Order and delivery tracking | Customers see order status and delivery updates |
| CSX-05 | Technical queries | Customers raise technical queries and service tickets from the portal |
| MKT-01 | Outbound outreach | BloomEngage outbound campaigns, including LinkedIn auto-messaging |
| MKT-02 | Inbound engagement | BloomConnect inbound lead capture and messaging automation, such as WhatsApp |
| MKT-03 | Built into the system | Outreach tools open inside the JB Elite system, so daily use needs no separate app |
| MKT-04 | CRM sync | Leads and replies from campaigns flow into the customer database and pipeline |
| MKT-05 | Starting credits | Usage credits for about 3 to 6 months included; reloads afterwards at JB Elite's cost |
| MKT-06 | Lifetime license | BloomConnect and BloomEngage licensed for life, with no recurring subscription |
| PLT-11 | Branding | JB Elite branding throughout; BloomConnect and BloomEngage shown with "Powered by Bloom DevLabs" |

## Ground rules
- **Ports:** backend **:8011**, frontend **:3011** (8001/3000 belong to another project; never touch them).
  API tests: `BACKEND_URL=http://localhost:8011 backend/.venv/bin/python -m pytest tests/<file>`.
  E2E: `cd e2e && E2E_API_URL=http://localhost:8011 E2E_WEB_URL=<your origin> npx playwright test <spec> --output=test-results-<you>`.
  Portal agent uses `http://localhost:3011`, marketing agent `http://127.0.0.1:3011` (one Chrome profile; separate
  origins keep login tokens apart). The backend reloads on save. Do not start or kill servers. No `yarn build` (disk).
  Delete your `e2e/test-results-<you>` when done.
- **File ownership is strict.** Only edit files you own (listed per agent). Need a change elsewhere? Put it in your report.
- Never commit. The lead commits.
- Unknowns: use the PLACEHOLDER rules the lead seeded; list every assumption in your report.
- Staff routes: `require(module, action)`; writes call `audit.log`; lists call `export.register`. Money in integer minor
  units. Datetimes UTC (`app.core.ids.now()`). State-claiming changes are **single conditional updates**; check
  `modified_count`. No em dashes in UI copy.

## Foundation already in place (lead)
- **Customer users.** `users` rows with `kind: "customer"`, `customer_code`, `company_id` (the customer's JB entity),
  `portal_role` in `purchasing | management | engineer | admin`, `role_ids: []`.
  - `modules/auth/deps.py`: `current_user` / `require` reject `kind == "customer"` (403) and tokens with `typ != "access"`.
    `portal_user` (new) accepts only `typ: "portal"` tokens for `kind == "customer"`, active, matching `token_version`,
    and re-checks that the email domain is still in the customer's `portal_domains` (401 otherwise).
  - `/auth/login` refuses customer users (they sign in at `/portal/login`).
- **Rules** (PLACEHOLDER, editable in super admin):
  - `modules/portal/rules.py`: `portal_visibility` `{section: [roles]}` with sections `orders`, `pricing` (quotes +
    RFQs), `machines`, `tickets`, `users`; `portal_access` `{invite_hours: 72, request_hours: 720, mfa_required: false}`.
  - `modules/marketing/rules.py`: `bloom_credits` `{starting_credits, months_covered: 6, reload_pack_credits,
    reload_price_minor, currency, warn_pct: 80, lifetime_license: true, license_note}`; `bloom_sync`
    `{default_owner_role: "sales_manager", create_opportunity: true}`.
- **Indexes** (`core/db.py`): `customers.portal_domains`, `portal_invites.token_hash` unique sparse,
  `portal_requests (email, status)`, `marketing_leads.external_id` unique, `bloom_events.event_id` unique.
- **Seed** `seed/p8a.py` reruns slices until each returns True (`seed_runs` `p8a_portal`, `p8a_marketing`);
  agents fill `seed/p8a_portal.py` and `seed/p8a_marketing.py` (`async def seed(db) -> bool`, rows carry `seed: "p8a"`).
  `scripts/reset_p8a.py` wipes P8a data; tell the lead about every new collection.
- **Grants** `P8_GRANTS` in `seed/roles.py`: marketing WORK for `sales_rep`, VIEW for `ceo` (sales_manager already LEAD).
- **Routers** mounted in `main.py`: `modules/portal/router.py` at `/api/portal`, `modules/marketing/router.py` at
  `/api/marketing`. Each router file is a stub the agent owns.
- **Frontend:** `App.js` routes `/portal/*` (outside `<Protected>`) to `pages/portal/Portal.jsx` and `/marketing/*` to
  `pages/marketing/Marketing.jsx`; `nav.js` marketing has `path: "/marketing"`. `lib/api.js` exports `portalApi`
  (token key `jb_portal_token`, 401 goes to `/portal/login`). `AppShell` reads the powered-by text from
  `/api/meta/branding`.
- **Support tools** `support/tools.create_ticket(client, ..., source="teams")` takes a `source` so the portal can reuse it.

## Agent P: Portal (CSX-01..05)
Owns: `backend/app/modules/portal/*` (except `rules.py`), `backend/app/seed/p8a_portal.py`, `tests/test_portal.py`,
`frontend/src/pages/portal/*`, `frontend/src/pages/sales/PortalAccessCard.jsx`, `e2e/tests/portal.spec.js`.
- Access (CSX-02): staff `GET/PUT /portal/admin/customers/{code}/domains` (require sales edit; domains lower-cased,
  validated, unique across customers); public `POST /portal/request-access {email, name, title}` always returns the
  same 202 body; a matching domain creates a `portal_requests` row (one pending per email). Approvers: staff with
  sales edit on that customer, or the customer's portal `admin`/`management`. Approve picks `portal_role`, creates the
  user (inactive until password set) and a `portal_invites` row (token hashed with sha256, single use, expires per
  `portal_access.invite_hours`), sends the link through the mock mail outbox. `POST /portal/set-password {token,
  password}` claims the invite in one conditional update. `POST /portal/login` reuses the lockout and password helpers in
  `modules/auth/router.py` (import, do not copy) and issues `make_token(sub, "portal", ...)`.
- Visibility (CSX-03): every route calls `section(user, name)` -> 403 when the role is not listed; every query filters
  `customer_code == user.customer_code`; responses use explicit allowlist projections (no cost, margin, supplier,
  internal notes, assigned staff details beyond first name).
- Orders (CSX-04): list/detail of the customer's sales orders with shipment tracking via `logistics/tracking.view`.
- Pricing: quotes (no drafts) and `POST /portal/rfq` -> `pipeline.new_opportunity(..., rfq=..., source="portal")`.
- Tickets and machines (CSX-05): list/detail own tickets (with SLA state, public events only); create via
  `support/tools.create_ticket(client, ..., source="portal")`; machines from `installed_equipment` with
  `machine_ai` prediction read-only.
- Users: portal admin/management list, change role, deactivate (own customer only; cannot remove the last admin).
- UI: `PortalShell` (JB logo, black/white, `#1F99DD`, works at 390px), pages Login, Request access, Set password,
  Orders + detail, Quotes & RFQ, Machines, Tickets + new, Users. Staff `PortalAccessCard` on the customer page (lead
  mounts it): domains, pending requests, portal users.
- Seed: `portal_domains` for 3 demo customers from their contact email domains; users
  `portal.purchasing@`, `portal.management@`, `portal.engineer@`, `portal.admin@` on `cus-0003.example` with password
  `SEED_ADMIN_PASSWORD`.

## Agent M: Marketing (MKT-01..06, PLT-11 for Bloom)
Owns: `backend/app/modules/marketing/*` (except `rules.py`), `backend/app/integrations/bloom/*`,
`backend/app/seed/p8a_marketing.py`, `tests/test_marketing.py`, `frontend/src/pages/marketing/*`,
`frontend/src/components/bloom/BloomEmbed.jsx`, `e2e/tests/marketing.spec.js`.
- Adapter `integrations/bloom/`: Protocol `list_campaigns()`, `campaign_stats(id)`, `credit_usage(since)`,
  `verify_signature(body, header)`; `BLOOM_MODE=mock|live`; live raises `NotImplementedError("needs Bloom API key")`.
- Webhook `POST /api/marketing/bloom/webhook` (no user auth): header `X-Bloom-Signature: sha256=<hex>` HMAC of the raw
  body with `BLOOM_WEBHOOK_SECRET` (dev default `jb-dev-bloom-secret`), compared with `hmac.compare_digest`; reject
  timestamps older than 5 minutes; dedupe by `event_id` (unique insert into `bloom_events`). Events `lead.created`,
  `reply.received`, `credits.used`.
- Sync (MKT-04): match by exact contact email, then by customer `portal_domains` / contact email domain. Matched ->
  activity on the customer (+ opportunity via `pipeline.new_opportunity(source="bloomengage"|"bloomconnect")` when no
  open one, owner = account owner). Unmatched -> `marketing_leads` queue; convert creates customer (`prospect: true`),
  contact and lead-stage opportunity; discard keeps the row. All audited. BloomConnect WhatsApp messages also go to the
  inbox (`inbox.receive(raw, channel="bloomconnect")`; lead adds the channel).
- Mock-only `POST /marketing/mock/event` signs and posts an event through the same handler (demo button).
- UI `/marketing`: tabs Campaigns (BloomEngage embed + stats table), Inbound (BloomConnect embed + recent inbound),
  Leads (queue, convert/discard, export), Credits & licence (balance, monthly use, projected run-out, reload price,
  lifetime licence note). `BloomEmbed` generalises `ConnectModal`'s load/timeout/open-in-new-tab handling; URLs from
  `REACT_APP_ENGAGE_EMBED_URL` / `REACT_APP_CONNECT_EMBED_URL`. "Powered by Bloom DevLabs" on each Bloom view.
- Credits: notify marketing LEADs once per period when usage crosses `warn_pct`.

## Reports
Each agent returns: files changed, new collections, assumptions (for CLIENT-BLOCKERS), test results (API + spec), and
anything needed in a lead-owned file.
