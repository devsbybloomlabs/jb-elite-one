# Admin guide: Client Support (sidebar "Client Support")

The Microsoft Teams agent that answers clients, the staff view of conversations and the tickets the agent opens, and the knowledge base it reads.

Roles: the `support` module is LEAD for Sales, Logistics and Service Managers, WORK for Sales Rep, Logistics Officer and Service Engineer, CEO level for the CEO.

How-to for users: [Client Support guide](../help-center/client-support.md).

## Conversations
- **Route:** `/support`, conversation page at `/support/:id`.
- **Roles:** every role with `support`.
- **Module:** `support`
- **Code:** `backend/app/modules/support/router.py` (`/api/support`), `agent.py`, `tools.py`, `matrix.py`, `frontend/src/pages/support/Support.jsx`
- **What:** Teams chats with clients, with status (open, waiting staff, waiting client, resolved), AI on or paused, owner and a waiting-time badge against the first-reply target.
- **Workflow:** verify a sender (**link-contact** ties a Teams account to a customer contact), take over a conversation (**pause** the AI, reply as staff, **resume**), assign, close. A contact holds one Teams link; **unlink-teams** first when moving it.
- **Automations:** `support_retry` runs every minute and re-sends queued Teams messages. The Teams webhook is `POST /api/support/teams/webhook`, proved by `TEAMS_CLIENT_STATE`.
- **Approvals:** the agent only acts within `support_matrix` (placeholder): order and quote status `auto`; technical questions `auto`; open a ticket `confirm` (client confirms); reschedule `staff_approval`; cancel order `refuse`. Staff approval items arrive in the AI review queue ([inbox-and-tasks.md](inbox-and-tasks.md)) as `support_action`, routed to the Service Manager.
- **Rules:** `support_matrix` (placeholder), `support_sla_seconds` (180, not a placeholder). Only verified senders get answers. Seeded demo senders are `aad-demo-0001` and `aad-demo-0003`.
> Test Teams messages (`POST /api/support/mock/inbound`, no UI button) only exist with `M365_MODE=mock`. Live Teams needs `M365_MODE=graph` plus `GRAPH_*` values and admin consent from JB Elite's tenant (open input, see `docs/CLIENT-BLOCKERS.md`).

## Tickets
- **Route:** `/support/tickets`.
- **Roles:** every role with `support`.
- **Module:** `support`
- **Code:** `GET /api/support/tickets`, `backend/app/modules/service/tickets.py` (`open_from_channel`), `frontend/src/pages/support/Support.jsx`
- **What:** service tickets that the agent (or staff) opened from a chat. They are the same `tickets` records Service works ([service.md](service.md)); the table links back to the conversation.

## Knowledge
- **Route:** `/support/knowledge`.
- **Roles:** WORK roles add articles; approving needs `support` approve (Sales, Logistics, Service Managers).
- **Module:** `support`
- **Code:** `backend/app/modules/support/router.py` (`/knowledge`, `/knowledge/{kid}/approve`)
- **What:** articles the agent may quote. A new article is a draft until a manager approves it.

## Metrics
- `GET /api/support/metrics` feeds response-time figures against `support_sla_seconds`. Whether the CEO dashboard reads them was not confirmed in code (unconfirmed, see [ceo-dashboard.md](ceo-dashboard.md)).

## Related
- Prompt injection: the agent flags instructions hidden in client messages and escalates to a person (`backend/app/ai/safety.py`, see `docs/security.md`).

## Switching the agent off
Pause the AI per conversation, or set an action to `refuse` or `staff_approval` in `support_matrix` to stop it acting. Switching the Client Support module off in Feature flags ([system.md](system.md#feature-flags)) closes the staff screens; whether the public Teams webhook also stops was not confirmed (it has no `require` check) (unconfirmed).
