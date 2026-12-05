# Admin guide: Inbox & Tasks (sidebar "Inbox & Tasks")

The AI email inbox (sorting, routing, draft replies and quotations), the task list, and the AI review queue where people approve what the AI proposes.

Roles: the `comms` module is LEAD for Sales, Purchasing, Logistics and Service Managers, WORK for the matching officers, Sales Rep, Service Engineer, Finance Manager and Accountant, CEO level for the CEO. The AI review queue uses module `ai` (WORK for those roles, CEO level for the CEO).

How-to for users: [Inbox & Tasks guide](../help-center/inbox-and-tasks.md).

## Inbox
- **Route:** `/comms`, message page at `/comms/:id`.
- **Roles:** every role with `comms`.
- **Module:** `comms`
- **Code:** `backend/app/modules/comms/inbox.py` (`/api/comms`), `routing.py`, `rfq.py`, `suppliers.py`, `replies.py`, `frontend/src/pages/comms/Comms.jsx`
- **What:** mail read from the shared mailbox, categorised by the AI (RFQ, order status, supplier update, complaint, invoice, general) and routed to a department and role by the `comms_routing` rule. Statuses: in review, assigned, replied, closed, spam, error.
- **Workflow:** open a message, correct the category if the AI got it wrong (reassigns it), draft a reply, send, close. An RFQ email can become a draft quotation ([sales.md](sales.md)). A supplier update email can be recorded against a purchase order ([purchasing.md](purchasing.md)).
- **Automations:** `email_poll` every 5 minutes (lock held up to 240 s) reads new mail. Carrier emails go through `comms/inbox.automate` into tracking ([logistics.md](logistics.md)). Messages due times: high priority 4 h, normal 24 h (`DUE_HOURS` in `comms/routing.py`).
- **Approvals:** the AI never sends. Replies that mention prices, discounts, refunds, penalties, guarantees or commitments, and replies to complaints, are marked **needs review**; a manager clears them in the AI review queue (action `draft_reply`). `M365_MODE=mock` is the default; `graph.py` is unproven against a live tenant.
> "Simulate inbound" (`POST /api/comms/mock/inbound`) only exists with `M365_MODE=mock`. It is a demo tool.

## Tasks
- **Route:** `/comms/tasks`.
- **Roles:** every role with `comms`.
- **Module:** `comms`
- **Code:** `backend/app/modules/comms/router.py` (`GET /tasks`, `POST /tasks/{tid}/done`), `frontend/src/pages/comms/Comms.jsx`
- **What:** tasks created from messages, visit action items and shortfall actions. Filters Open, Done, All. Overdue open tasks show in red. Rep accounts can hold hundreds of open tasks in the dev DB, so search or filter instead of scanning.

## AI review queue (sidebar "AI Assistant")
- **Route:** `/ai/reviews`.
- **Roles:** Sales, Purchasing, Logistics, Service, Finance managers and their staff (WORK), CEO.
- **Module:** `ai`
- **Code:** `backend/app/ai/gateway.py` (`gateway.decide`), `backend/app/modules/ai/router.py` (`/api/ai/reviews`, `/api/ai/always-human`), `frontend/src/pages/AiReviews.jsx`
- **What:** every AI action is routed by `gateway.decide`. It runs alone only when the matrix mode is `auto`, the case is within the rulebook and confidence is at least the threshold (default 0.8, rule `ai_confidence_threshold`, or the action's own threshold). Otherwise it becomes a review item for the role in `route_to_role`, or for the named person in `escalation_contacts`.
- **Workflow:** open an item, read the summary and reason badge, **Approve**, **Reject** or **Edit** then **Approve edited**. Side effects run in `@gateway.on_resolved(action)` handlers.
- **Approvals:** these actions are locked to human review and cannot be set to auto: `pricing_exception`, `discount_above_limit`, `new_commercial_commitment`, `payment`, `journal_adjustment`. Locked items notify at the urgent tier.
- **Tuning:** change modes, thresholds and reviewers in Super Admin > Rules & approvals > Automation matrix ([system.md](system.md#automation-matrix)). Usage and failures: Super Admin > AI usage.

## Rules (all PLACEHOLDER until confirmed)
`comms_routing`, `automation_matrix`, `ai_confidence_threshold`, `escalation_contacts`. `ai_redaction` (not a placeholder) masks government ids, bank and card numbers and passwords before text goes to the model; turn it off only to troubleshoot.

## Related
- Teams conversations are separate: [client-support.md](client-support.md).
- AI data handling: `docs/ai-data-protection.md`.
