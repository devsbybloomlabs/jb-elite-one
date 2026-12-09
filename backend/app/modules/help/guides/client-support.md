---
title: Care Line (Client Support)
summary: How the AI agent answers clients in Microsoft Teams, what it may do on its own, and how staff verify senders, take over chats, approve requests and keep the knowledge base.
roles: sales_manager, sales_rep, logistics_manager, logistics_officer, service_manager, service_engineer, ceo
primary: sales_manager, service_manager
---
Clients chat with JB Elite in Microsoft Teams. An AI agent answers them using only that client's own records and approved knowledge, and hands anything sensitive to staff. Open **Care Line** in the sidebar. It has three tabs: **Conversations**, **Tickets** and **Knowledge**.

![Care Line: Teams conversations and response times](img/client-support-1.jpg)

## How the Teams agent decides what it may do
The agent only answers verified clients, and only about their own orders, quotations, machines and tickets. Each kind of request has a fixed rule, checked by the system (not by the AI):

| Client asks for | What the agent does |
|---|---|
| Order and delivery status | Answers straight away |
| Quotation status | Answers straight away |
| Technical questions about the client's equipment | Answers straight away |
| Open a service ticket | Asks the client to confirm (yes or no), then opens it |
| Reschedule a delivery or visit | Asks staff to approve first, then tells the client |
| Cancel an order | Refuses and hands the chat to a person |

These rules are a PLACEHOLDER the admin will confirm before go-live. Anything the agent cannot do, or does not understand, goes to a person. It never makes price, discount or payment commitments.

## How to read the Conversations list
1. Open **Care Line** > **Conversations**.
2. The tiles at the top show **Requests (30 days)**, **Avg first reply**, the share answered within the target, **Avg resolution**, **Waiting on staff** and **Failures (24 h)**.
3. Filter by status, or tick **Mine** to see only your conversations.
4. Each row shows the client (or **Unverified sender**), the last message, status, whether the **AI** is on or paused, the **Owner**, and how long the client has been **Waiting** (red when past the target).
5. Click a row to open the conversation.

## How to verify a Teams sender
The agent will not share any records with a sender who is not linked to a client contact. You will see a warning on the conversation. Managers (Sales, Logistics or Service Manager) can fix this:
1. Open the conversation and click **Verify sender** in the warning.
2. Choose the **Customer**, then the **Contact** this person is.
3. Click **Verify and link**.

From then on the agent recognises this person by their Teams account, never by what they type. A contact can be linked to only one Teams account, so contacts already linked are not listed. Only verify someone you are sure works for that client.

## How to take over a conversation
1. Open the conversation.
2. Click **Take over**. The AI pauses in this conversation and you become the owner.
3. Type in **Reply as yourself** and click **Send in Teams**.
4. When you are done, click **Resume AI** to let the agent answer again, or **Mark resolved**.

Sending a reply yourself also pauses the AI in that conversation.

## How to approve a client request the agent passed to staff
When a client asks for something that needs staff approval (such as rescheduling), the agent tells them it is not done yet and the conversation shows **waiting staff**.
1. Open **JB AI** > **AI review queue**.
2. Find the request. Click **Open the Teams conversation** for context if needed.
3. Click **Approve** (or **Edit** first) or **Reject**. The agent tells the client the result.

## How to handle an escalated conversation
The agent hands a conversation to a person when the sender is unverified, the request is not allowed, a tool failed, or the message looks like it contains hidden instructions. The reason shows in the **Status** card.
1. Open the conversation from the list (status **waiting staff**).
2. Read the reason, then **Take over** and reply, or verify the sender if that was the problem.
3. Click **Mark resolved** when the client's issue is closed.

## How to see tickets the agent opened
1. Open **Care Line** > **Tickets**. The filter shows **Open** tickets; switch to **All** for every ticket.
2. Click **Conversation** to see the chat, or **Service ticket** (if you can see Service) to dispatch an engineer. Dispatch, work orders and reports are handled in **Service**.

![Approved knowledge articles the agent may use](img/client-support-2.jpg)

## How to add a knowledge article
The agent may only use approved articles for general answers.
1. Open **Care Line** > **Knowledge** and click **Add article**.
2. Enter a **Title** and the **Content**, then click **Save**.
3. The article shows **not approved** until a manager clicks **Approve**. Only then can the agent use it.

## How the response time target works
The first-reply target is 3 minutes (a PLACEHOLDER the admin will confirm). The clock starts when a client writes and stops at the first reply. Each conversation's **Status** card shows **First reply**, **Resolution** and **Within target**.

## What the statuses mean
| Status | Meaning |
|---|---|
| open | A client wrote and the agent is handling it. |
| waiting staff | Needs a person: escalated, unverified sender or waiting for approval. |
| waiting client | The agent or staff replied, or asked the client to confirm. |
| resolved | Finished. A new message from the client opens it again. |

In the chat, a **verified** badge means the agent checked the result in the system. **not done yet** means the request is waiting for approval. **not delivered** means a reply did not reach Teams.

## FAQ
### Why won't the agent answer this client?
The Teams sender is not linked to a client contact. A manager must verify the sender first.

### Contact is "already linked to another Teams account". What now?
One contact can hold one Teams link. Ask your super admin to unlink the old account before linking the new one.

### Can the agent cancel an order or change a price?
No. Cancelling is always refused and handed to a person, and the agent never makes commercial commitments.

### How do I stop the AI replying in a chat?
Click **Take over** on the conversation. It stays paused until you click **Resume AI**.

### Where is "Simulate Teams message"?
It is a demo-only button for testing. Real messages arrive from Microsoft Teams.

## Who to ask
- Verifying senders, approving articles and client requests: your Sales, Logistics or Service Manager.
- Service tickets and engineer visits: your Service Manager.
- System problems (messages not delivered, failures): your super admin or Bloom DevLabs support.
