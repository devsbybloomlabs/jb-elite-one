# Teams AI Support Agent: Feasibility Report (TMS-01)

**Status:** DRAFT. Built and tested against mock Microsoft 365 adapters. The live test on Bloom's M365 developer tenant needs Graph app credentials. The final test on JB Elite's tenant needs admin consent (client input 4, see [CLIENT-BLOCKERS](CLIENT-BLOCKERS.md)).
**Scope reference:** Annex B-1 section 4A (TMS-01 to TMS-12), Sched. E 2.5 (reply route agreed in writing after this test).

## 1. What is proven today (mock tenant)

The whole agent loop runs in the product against mock Graph adapters (`backend/app/integrations/m365/mock.py`). API tests cover it (`tests/test_support.py`), as do E2E tests (`e2e/tests/support.spec.js`, `p2-flow.spec.js`).

| Step | How it works | Evidence |
|---|---|---|
| Intake (TMS-02) | `POST /api/support/teams/webhook` answers Graph's `validationToken` handshake, checks `clientState`, and queues each `(chat, message)` pair once (idempotency key). Processing runs in-process; the `support_retry` job retries with backoff up to 5 times. | webhook test: validation, rejected clientState, duplicate notification |
| Client matching (TMS-03) | The sender's Teams (AAD) id must be linked to a verified contact. Staff link it once with "Verify sender". IDs or names typed in a message are never used. | unmatched sender gets a hold reply plus an escalation |
| Isolation (TMS-04) | The model only sees this conversation, this client's open orders and quotes, and approved knowledge articles. Every tool re-filters by the verified `customer_code`. | another client's order number returns "couldn't find order" |
| Actions (TMS-05) | `order_status`, `quote_status`, `create_ticket`, `request_reschedule`, `cancel_order`. These are named, narrow, and run by the backend after a permission check. | |
| Automation Matrix (TMS-06) | Rule `support_matrix`, with modes auto, confirm, staff_approval and refuse. It is enforced in the backend, never by the prompt. | confirm then ticket; staff approval then reschedule; cancel refused |
| Replies (TMS-07) | Posted back into the same chat through the Teams adapter. | mock route |
| Verified completion (TMS-08) | The reply is built from the tool result after re-reading the database. Partial results are reported as partial ("not done yet"). | ticket number shown only after the DB confirms it |
| Human takeover (TMS-09) | "Take over" (or any staff reply) pauses the AI in that conversation. New client messages notify the owner. "Resume AI" hands it back. | takeover test |
| Support inbox (TMS-10) | Client Support screen shows status, owner, AI on/off and waiting time. | |
| Audit and times (TMS-11) | Every request, action, outcome and reply is in the audit trail. First reply and resolution are timed separately against the 180 s target (`support_sla`). | metrics endpoint and tiles |
| Safeguards (TMS-12) | Message text is wrapped as untrusted data, an injection detector escalates instead of acting, tools are allowlisted, and failures (model, Graph sign-in, reply delivery) are counted and alert super admins after 3 in 15 minutes. | injection test |

## 2. Test plan on the Bloom M365 developer tenant (pending credentials)

1. Register an app in the Bloom developer tenant with application permissions `ChatMessage.Read.All` (or `Chat.Read.All`), `Mail.ReadWrite` and `Mail.Send`, then grant admin consent.
2. Set `M365_MODE=graph`, `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `GRAPH_MAILBOX` and `TEAMS_CLIENT_STATE` on staging. Expose `/api/support/teams/webhook` over HTTPS.
3. Create a subscription on `/chats/getAllMessages` (`GraphTeams.subscribe`) and renew it before the 60-minute expiry. A renewal job still needs to be added.
4. From a second dev-tenant user, send a 1:1 chat and a group-chat message. Record: notification received, message fetched, matched, and the reply delivered.
5. Repeat with an external (guest/federated) user. This is the conversation type JB Elite's clients most likely use.
6. Measure first-reply time end to end against the 3-minute target.

## 3. Reply route options (TMS-07, decided after the test)

| | A. Connected support account | B. Teams bot (Bot Framework / Azure Bot) |
|---|---|---|
| How | The AI posts as a named JB Elite support user through a delegated token | The AI posts as a "JB Elite Support" bot installed for clients |
| Works with external clients | Yes, in existing 1:1 and group chats | Only where the bot can be added (needs app setup on the client side for cross-tenant chats) |
| Setup | One licensed M365 user; delegated consent; token refresh | Azure Bot resource, Teams app manifest, admin approval |
| Risk | Token expiry and sign-in failures (monitored, TMS-12); replies look like a person | Clients must accept or install the bot; more moving parts |
| Current code | `GraphTeams.post_reply` raises until a route is chosen, so nothing is sent by surprise | same |

**Recommendation (provisional):** Route A for the pilot, because it works inside the chats clients already use with JB Elite staff. Revisit B if JB Elite wants a branded bot later. This needs written agreement after the test (Sched. E 2.5).

## 4. What remains for JB Elite's tenant (client input 4)

- Admin consent for the app registration, plus a licensed support account (Route A).
- Confirm which conversation types clients use (1:1, group, external/federated) and run steps 4 to 6 again on their tenant.
- Agree the reply route in writing, then finalise this report.
- Name the escalation people (client input 8). Until then, escalations go to the first active service manager.

## 4a. Bot route for staff (P26D)

Separate from the client reply route above: JB Elite staff get a Teams bot (`/api/m365/teams/bot/messages`) that sends approvals and alerts as Adaptive Cards and takes Approve or Reject. It only talks to linked staff in personal chats, so it does not depend on clients installing anything. Inbound calls are verified against Bot Framework's signing keys; mock mode accepts unsigned calls on DEMO_LOGIN servers only. Needs an Azure Bot registration, its secret, and the Teams app package (`teams-app/`). The Teams tab must be served without `X-Frame-Options: DENY` (allow `frame-ancestors` for teams.microsoft.com and *.office.com on the frontend host).

## 5. Known limits

- Mock mode only. The Graph adapters (`integrations/m365/graph.py`) are written against Graph v1.0 but have not been run.
- Subscription renewal is not scheduled yet. It is needed before live use.
- Email bodies from Graph arrive as HTML. They are stored as-is and should be converted to text before the model reads them.
