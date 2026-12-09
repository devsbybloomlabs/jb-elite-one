---
title: JB AI, the AI assistant
summary: Ask JB AI in plain words to look things up across JB Elite One or to prepare a task or action for you to confirm. Where to find it, what it can and cannot do, and the AI review queue.
roles: super_admin, ceo, finance_manager, accountant, sales_manager, sales_rep, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, service_manager, service_engineer, hr_officer, staff
---
**JB AI** is the assistant built into JB Elite One. You ask in plain words, and JB AI looks the answer up in the system as you. It can also prepare an action, such as a task or a clock-in, but it never runs one until you press **Confirm**.

JB AI only sees what your role allows. If you cannot open a part of the system, JB AI cannot read it for you either.

## How to open JB AI
- Click **JB AI** in the sidebar to open the full page, or tap the **JB AI** tab at the bottom of the phone.
- Or click the **JB AI** button in the top bar (or press **Ctrl+J**, **Cmd+J** on a Mac) to open it as a popup on any page. On a phone it opens as a sheet that leaves space at the top and rises above the keyboard; swipe it down to close it. The popup has a link to the full page.
- Earlier chats are listed on the full page under **Earlier chats**. Click one to continue it, or the bin icon to delete it.

## How to look something up
1. Type a request, for example **Show overdue invoices**, **What is the forecast?**, **List my open tasks**, **Open service tickets** or **Any low stock?**.
2. Press **Send**. JB AI shows a card for each place it looked, such as **Looked at: List invoices**, with a short summary.
3. Under the answer, **Sources** are links to the pages the answer came from. Click one to see the full records.

## How to ask JB AI to do something
1. Type what you want, for example **Create a task to call Acme about the quote** or **Clock me in**.
2. JB AI shows a card that says **Wants to do** with what it will submit. Nothing has changed yet.
3. Click **Confirm** to run it as you, or **Cancel** to drop it. A confirmed action goes through the same checks and approvals as if you had done it yourself, and it is recorded in the audit trail under your name.

A proposal that you do not confirm within an hour expires.

## What JB AI will not do
JB AI cannot sign you in, change passwords or security settings, decide approvals, resolve AI reviews, post journals, release payments, run payroll or commissions, or change administration settings. It tells you where in the app a person does those. If your role cannot use a part of the system, the card says **Your role cannot use that part of the system**.

## What if JB AI says it is in demo mode
Until an AI provider key is connected, JB AI uses built-in matching: it understands common requests (invoices, forecast, tasks, tickets, stock, orders, leave, clock in) but not free-form questions. Once a provider (Anthropic, OpenAI, OpenCode or OpenRouter) is connected in **Control Room** > **Integrations**, JB AI answers freely. If one provider fails, the next one in the routing list answers. Super admins can see which provider answered each call, and how often a fallback was needed, under **Control Room** > **AI usage**.

## The AI review queue
Items the AI was not sure about wait for a person in the **AI review queue**. Open it from the **AI review queue** button at the top of the JB AI page, then click **Approve** or **Reject**.

## FAQ

### Why did JB AI say it could not do something?
Either your role does not allow it, or it is something only a person may do, such as paying or approving. Do it from the part of the app that owns it.

### Can JB AI change something by mistake?
No. Every change shows a **Wants to do** card first and runs only when you click **Confirm**. **Cancel** drops it.

### Who can see my chats with JB AI?
Only you. Changes you confirm are also recorded in the audit trail under your name.

## Who to ask
Your super admin for AI provider keys and settings (Control Room > Integrations), or Bloom DevLabs support for system problems.
