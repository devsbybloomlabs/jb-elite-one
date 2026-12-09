---
title: The Desk (Inbox & Tasks)
summary: How the AI sorts incoming email and messages, routes them to the right person, drafts replies and quotations, and how you work your tasks.
roles: sales_manager, sales_rep, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, service_manager, service_engineer, finance_manager, accountant, ceo
primary: sales_rep, purchasing_officer, logistics_officer
---
Every email and message sent to JB Elite (email, WhatsApp, Viber, WeChat) lands in one inbox. The AI reads each one, sorts it, sends it to the right person as a task and drafts a reply. A person always sends the reply. Open **The Desk** in the sidebar. It has two tabs: **Inbox** and **Tasks**.

![Inbox: messages sorted by AI category](img/inbox-and-tasks-1.jpg)

## How the AI sorts and routes a message
When a message arrives, the AI:
1. Matches the sender to a customer, supplier or contact.
2. Picks a **Category**: RFQ, Order status, Supplier update, Complaint, Invoice, General or Spam. The percentage next to the category is how confident it is.
3. Sets a priority and writes a one-line summary.
4. Creates a task for the right department and gives it to the least busy person in that role (for sales items, the customer's account owner first).

Default routing (a PLACEHOLDER rule the admin will confirm before go-live):
| Category | Goes to |
|---|---|
| RFQ | Sales Representative |
| Order status | Logistics Officer |
| Supplier update | Purchasing Officer |
| Complaint | Service Manager |
| Invoice | Accountant |
| General | Sales Manager |

If the AI is unsure about the category (below the confidence threshold, 80% by default), the message is marked **in review** and a person checks it in **JB AI** > **AI review queue**. Spam is set aside only when the AI is confident.

## How to find a message in the inbox
1. Open **The Desk** > **Inbox**.
2. Click a category button (**All**, **RFQ**, **Order status** and so on) to filter. The small number on each button is how many messages it holds.
3. Type in **Search subject, sender**, or use the status filter (**Open and recent** by default).
4. Tick **Assigned to me** to see only your messages.
5. Click a row to open the message.

## How to read a message page
- **Message**: the AI's summary and the full text.
- **Sorting**: category and confidence, status, priority, department, **Owner** and **Task due**. If it was escalated, the reason shows here.
- **Sender**: who the AI matched the sender to, with a link to the customer.
- **What the AI did**: every action the AI took and its result.
- **Sent to a person**: anything the AI handed to a person, with a link to the AI review queue.

If you see a red warning about possible hidden instructions, the AI did not act on the message. A person decides what to do.

## How to correct the category
1. Open the message.
2. Under **Sorting**, choose the right one in **Correct the category**.
3. Click **Apply**. The message is re-sorted and routed again to the matching department.

## How to send a reply drafted by the AI
1. Open the message. The **Reply drafted by the AI** card shows the draft.
2. Read it and edit the text if needed. Click **Save edit** to keep changes without sending.
3. Click **Send reply**. It goes out on the same channel the customer used.
4. Not happy with the draft? Click **Draft again** for a new one.

The AI never sends a reply on its own. Supplier updates and spam get no draft.

## How sensitive replies are approved
A draft is marked **needs review** when it is a reply to a complaint, or when it mentions prices, discounts or commitments. Then:
1. You can read it but cannot edit or send it.
2. A manager (Sales, Purchasing, Logistics or Service Manager) approves it in **JB AI** > **AI review queue**, or opens the message, edits the reply and sends it.
3. Once approved, the draft becomes **ready** and anyone working the message can click **Send reply**.

## How to turn an RFQ email into a draft quotation
For confident RFQs from a known customer contact, the AI drafts the quotation by itself and reserves the stock. You will see it in the **Quotation** card on the message.

If there is no draft yet:
1. Open the RFQ message.
2. In the **Quotation** card, click **Draft quotation with AI**. (You need Sales access to create quotations.)
3. If every item matches the catalog, the draft is created. If something is unclear, it is sent to a person for review with the extracted lines attached.
4. Click the quotation number to check prices and send it from **Deal Room**. Discounts and price exceptions still need the normal approval.

## How supplier update emails are handled
When a supplier emails a new delivery or ship date, the AI finds the PO number and records the new commitment on the purchase order. The customer's ETA moves with it and delay risk is checked again. The PO appears in the **Purchase order** card on the message. A supplier can only update its own POs; anything unclear goes to the Purchasing Manager.

![Tasks assigned to you](img/inbox-and-tasks-2.jpg)

## How to work your tasks
1. Open **The Desk** > **Tasks**. **Mine only** is ticked and the filter shows **Open** tasks.
2. Untick **Mine only** to see your team's tasks, or switch the filter to **Done** or **All**. Use **Search tasks** to find one.
3. Click a task to open the message (or field visit) it came from.
4. When finished, click **Done** on the task row.

High-priority tasks are due in 4 hours, normal ones in 24 hours. A due date shown in red is overdue.

## How to close a message
Open the message and click **Close** at the top when nothing more is needed. Click **Back to inbox** to return to the list.

## What the statuses mean
| Status | Meaning |
|---|---|
| new | Just arrived, the AI has not finished sorting it. |
| in review | The AI was unsure; a person is checking the category. |
| assigned | Sorted and given to an owner as a task. |
| replied | A reply was sent. |
| closed | Finished. |
| spam | Set aside as spam. |
| error | The AI could not process it; your super admin should look. |

Reply draft statuses: **ready** (can be sent), **needs review** (a manager must approve first), **sent**, **rejected** and **failed** (the AI could not draft; write your own or click **Draft again**).

## FAQ
### Why can't I send this reply?
The draft is **needs review** because it is about a complaint or mentions prices, discounts or commitments. A manager must approve it in the AI review queue first.

### The AI put a message in the wrong category. What do I do?
Use **Correct the category** on the message page and click **Apply**. It is routed again to the right department.

### Why was a message given to someone else and not me?
The AI gives each task to the person with the fewest open tasks in the right role, and sales items to the customer's account owner first. If it belongs to another category, correct the category; otherwise ask your manager.

### Where is the "Simulate inbound" button?
It only exists in the demo setup, to drop in a test message. In the live system, messages come straight from Outlook and the messaging apps.

### Does the AI ever send emails by itself?
No. It sorts, routes and drafts. A person always sends replies, and sensitive replies need a manager first.

## Who to ask
- Routing or a task that should be someone else's: your department manager (Sales, Purchasing, Logistics or Service Manager).
- Approving a sensitive reply: your Sales Manager or the manager of the department.
- System problems or messages stuck in error: your super admin or Bloom DevLabs support.
