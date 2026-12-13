---
title: Customer Portal
summary: How customers use the JB Elite customer portal, and how JB Elite staff give, manage and remove a customer's portal access.
roles: sales_manager, sales_rep, service_manager, ceo
primary: sales_manager
---
The customer portal lets approved customers see their own orders, quotations, machines and service tickets, and send RFQs and tickets, without emailing JB Elite. Customers use it at **/portal** (it has its own sign-in, separate from the staff app). Staff manage each customer's access on the customer page in **Deal Room**, on the **Portal access** tab. The first part of this guide is for customers; the second part is for JB Elite staff.

## How a customer requests portal access
1. Go to the portal sign-in page and click **Request access**.
2. Enter your **Company email**, **Full name** and, if you like, **Job title** (it helps your admin pick the right access).
3. Click **Send request**.

Access is given by company email domain. You only get an email if your company's domain is approved for the portal and your request is approved. The page shows the same message either way, so it never reveals which companies use the portal.

## How a customer sets a password from the invite email
1. Open the link in your invite email.
2. Check your **Email**, then enter a **New password** (at least 10 characters) and **Repeat password**.
3. Click **Set password and sign in**.

If the page says "Link not valid", the link has expired or was already used. Ask your company's portal admin or your JB Elite account manager to send a new invite.

## How a customer signs in to the portal
1. Go to the portal sign-in page.
2. Enter your **Company email** and **Password**, then click **Sign in**.
3. The portal opens on the first section your role can see. Use the tabs at the top to move between sections. Click **Sign out** when you are done.

![Customer portal: orders and their delivery status](img/customer-portal-1.jpg)

## How a customer tracks an order
1. Open **Orders**. Use **Search orders** (order or PO number) and **Show** (All orders, Open, Delivered) to find it.
2. Each order shows its status, your PO number and the expected or delivered date. A carrier tracking number appears when it has shipped.
3. Click an order to see its progress (**Order received**, **Packed**, **Shipped**, **Delivered**), **Details**, **Deliveries** with carrier tracking updates, and **Items** with how many of each have shipped.

If an order is running late, the order page says so and shows the new expected date. Prices on orders show only to people who can see **Quotes & RFQs**.

## How a customer views quotations and sends an RFQ
1. Open **Quotes & RFQs**. The **Quotations** list shows each quote's total, items and **valid until** date. Filter with **Status**.
2. Click a quotation to see its items, prices, discounts and lead time. To accept, send your purchase order to your JB Elite account manager quoting the quotation number.
3. To ask for prices, click **New RFQ**.
4. Fill in **What do you need?**, and optionally **Your reference** and **Needed by**.
5. Under **Items**, enter each item's description, **Part number (if known)** and **Quantity**. Click **Add item** for more lines.
6. Add **Notes** (delivery site, brand preferences) and click **Send RFQ**.

Track your requests on the **My RFQs** tab. Each shows Received, Quoted, Ordered or Closed, and the quotation numbers once JB Elite has quoted.

## How a customer checks machines and reports a problem
1. Open **Machines** and search by serial, model or site.
2. Click a machine to see its manufacturer, install date and site, **Parts due for replacement** (estimates from service history; your JB Elite engineer confirms on site) and its tickets.
3. Click **Report a problem** to raise a ticket for that machine.

## How a customer raises and follows a service ticket
1. Open **Tickets** and click **New ticket** (or use **Report a problem** on a machine).
2. Enter a **Subject**, pick the **Machine** (or "Not about a specific machine"), set **Urgency** (Normal, or Urgent: production is affected) and describe the problem in **Details**.
3. Click **Raise ticket**. JB Elite's service team is notified at once.
4. Open the ticket to see the assigned **Engineer**, **Target resolution** time, engineer visits and **Updates**. Use **Show** to switch between open, closed and all tickets. While the ticket is open, write in **Messages** and click **Send** to add details or ask a question; the service team is notified, and their replies appear there too.

## How a portal admin approves people from their own company
Portal admins and top management see **Users**.
1. Open **Users**. **Access requests** lists people from your company who asked for access.
2. Pick a role for the person, then click **Approve**. They get an email to set a password. Click **Decline** to refuse.
3. Under **Portal users**, change anyone's role from the role list, click **Resend invite** for someone who has not set a password yet, or **Deactivate** someone who left (this signs them out at once). **Reactivate** restores access.

Only a portal admin can give the **Portal admin** role, and your company must always keep at least one active portal admin. You cannot deactivate yourself.

## What each portal role sees
| Portal role | Sections (default) |
|---|---|
| Purchasing | Orders, Quotes & RFQs |
| Top management | Orders, Quotes & RFQs, Users |
| Engineer | Orders, Machines, Tickets |
| Portal admin | Orders, Users |

This is the portal visibility rule. It is a PLACEHOLDER your super admin confirms with JB Elite before go-live, and it can change per section.

![Customer page > Portal access: approved domains and access requests](img/customer-portal-2.jpg)

## How staff approve a customer's email domains
1. Open **Deal Room** > **Customers**, open the customer, then the **Portal access** tab.
2. Under **Approved email domains**, type the domain in **Add domain** (for example customer.com) and click **Add domain**.
3. To remove one, click the x on its chip.

Anyone with an email at an approved domain can request access. With no domains, the portal is closed for that customer. A domain can belong to only one customer, and JB Elite's own staff domains cannot be added. You need edit rights in Sales to change domains.

## How staff approve a customer's access request
1. Staff get a "Portal access request from ..." notification (the account owner and sales managers). Open it, or go to the customer's **Portal access** tab.
2. Under **Access requests**, pick a **Portal role** for the person and click **Approve**. An invite email goes out. Click **Decline** to refuse.
3. Under **Portal users**, change roles, **Resend invite**, **Deactivate** or **Reactivate**, the same as the customer's own portal admin.

## What happens when staff remove a domain
Removing a domain revokes access at once: every portal user at that domain is signed out and can no longer sign in, and open requests from that domain are closed. Add the domain back to restore access for users who still have accounts.

## Where portal RFQs and tickets go for staff
- A portal RFQ becomes an opportunity in the Sales pipeline for the customer's account owner, who gets a notification. Reply with a quotation as usual; once sent, it appears in the customer's **Quotations**. Draft quotes and internal approvals never show in the portal.
- A portal ticket becomes a service ticket with the normal SLA clock and AI triage. The service team works it in **Service**, and the customer sees the engineer, visits and updates.

## What the portal statuses mean
| Status | Meaning |
|---|---|
| invited | Approved, but has not set a password yet. |
| active / inactive | Can sign in / access removed. |
| sent / accepted / declined / expired | Quotation is open, accepted, lost, or past its valid-until date. |
| on time / at risk / overdue | Ticket's progress against its target resolution time. |
| urgent | Ticket raised as production affected. |

## FAQ
### A customer says they never got an email after requesting access. Why?
Their email domain is probably not on the customer's **Approved email domains**, or the request is still waiting. Check the customer's **Portal access** tab. Requests stay open for a set time (a PLACEHOLDER, default 30 days) and then expire.

### The invite link has expired. What now?
Invite links last a limited time (a PLACEHOLDER, default 72 hours). Click **Resend invite** on the person under **Portal users**.

### Why can't a portal user see prices or a section?
Each portal role sees only the sections in the portal visibility rule. Change the person's role, or ask your super admin if the rule itself needs to change.

### Can a customer see another customer's data?
No. Every portal page shows only the signed-in person's own company.

### Can a customer accept a quotation in the portal?
Not yet. They send their purchase order to the account manager quoting the quotation number.

## Who to ask
- Customers: your company's portal admin, or your JB Elite account manager.
- Staff: the customer's account owner or your Sales Manager for access decisions; your Service Manager for tickets; your super admin or Bloom DevLabs support for portal problems or the visibility rule.
