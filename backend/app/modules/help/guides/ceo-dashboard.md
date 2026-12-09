---
title: Command Deck (CEO Dashboard)
summary: The CEO view of bookings, revenue, gross profit and cash against target and forecast, the filters, operations and performance panels, the daily digest, Ask the AI with cited answers, and management report downloads.
roles: ceo, finance_manager, sales_manager, super_admin
primary: ceo
---
The **Command Deck** tab is one page that shows how the business is doing right now, why, and what to look at next. Open it from the top of the sidebar.

![CEO dashboard: Ask box, filters and headline numbers](img/ceo-dashboard-1.jpg)

## How to filter the CEO view
1. Open **Command Deck**. The filter bar sits under the Ask box.
2. Choose the **Period** (Month, Quarter or Year) and a **Date in period**.
3. Narrow by **Company**, **Country**, **Department**, **Supplier** or **Product line** as needed.

Every panel below the filters, and the management reports, follow these choices. Money is shown in PHP.

## What the headline numbers show
The four headline cards are **Bookings**, **Revenue**, **Gross profit** and **Cash**. Each card shows:
- the value for the period, with a bar toward the target;
- a badge with how far it is above or below **Target** (for cash, above or below the **Floor**, the minimum cash level);
- the **AI forecast** for the end of the period (for cash, the **Period end** balance);
- the **Margin** where it applies.

Targets are placeholders until the client's targets arrive; the page says so while that is true.

## What the operations panel shows
**Operations** shows open work across sales, purchasing, logistics and finance: **Open quotations**, **Purchase orders**, **Deliveries** (with delayed orders), **Receivables**, **Payables** and **Collections this period**. Click a tile to open the matching list, if your role has access to that area.

## What the performance panel shows
**Performance** covers sales conversion, service, machines, competitors, KPIs and commissions:
- **Visit conversion**: **Visits**, **Visit to RFQ**, **RFQ to quote**, **Quoted RFQ to PO** and **Quote win rate**.
- **Country and company performance**: revenue, gross profit and margin by country and company.
- **Engineer performance**: jobs and fix rate per engineer, with **Open tickets**, **At risk / past SLA**, **First-time fix**, **Avg resolution** and **Repeat failures**.
- **Machines at risk** and **Competitor opportunities**.
- **KPIs and commissions**: attendance, sales target attainment, and **Commissions pending approval** (draft or submitted runs).

## What the live today section shows
Under **Live today** you see **Sales by month** (customer orders, last 12 months), **Deliveries**, **Open quotations**, **Inventory and purchasing** and **After-work reports today** from engineers.

## How to read the daily digest
1. Scroll to **Daily digest**.
2. Pick a **Day** (it opens on the latest one).
3. Read the highlights, then the **Visit reports** from sales reps and **Engineer reports** from service, each with a fixed or follow up badge.
4. Click a row to open the visit or the work order.

The digest is built automatically from visit minutes and after-work reports. It is also sent to the CEO each day.

![An answer with recommended actions and its sources](img/ceo-dashboard-2.jpg)

## How to ask the AI a question
1. Type a question in the box at the top of the page, for example "Why are sales below target?", and press Enter or click the arrow. You can also click a suggestion such as **Which orders are late?** or **What should I focus on?**.
2. Read the answer, the **Recommended actions** and the **Sources**.
3. Click a source to open the record it came from (an order, invoice, ticket, visit or customer).

Every answer cites real records so you can check it. The AI only reads and explains; it does not change anything. Prices, discounts, payments and journals always go to a person for approval elsewhere in the system.

## How to download management reports
1. Set the filters at the top of the page first.
2. Scroll to **Management reports**.
3. Click **Excel** or **CSV** next to the report you need: **Sales by period**, **Pipeline and forecast**, **Receivables aging**, **Service performance**, **Supplier performance** or **KPIs and commissions**.

The file downloads with the figures for your current filters. This panel only appears for roles allowed to export from the dashboard (the CEO and super admin).

## FAQ
### Why does a headline card say the target is "not set"?
No target has been entered for that measure, company or period. Targets are placeholders until the client confirms them; the admin sets them before go-live.

### Why does Cash show a floor instead of a target?
For cash, the goal is to stay above a minimum balance. The badge shows how far above or below that floor you are.

### Why can't I open a source or a tile?
The link opens a module your role cannot see. The figure is still shown; ask a colleague in that area for detail.

### Why don't I see Management reports?
Only roles with export rights on the dashboard see them. Ask your super admin if you need access.

### How current are the numbers?
The headline and operations panels read live data each time you open or filter the page. The digest covers one day at a time.

## Who to ask
Your Finance Manager for revenue, cash and receivables figures. Your Sales Manager for bookings, pipeline and forecast. Your Service Manager for engineer and machine figures. For system problems, your super admin or Bloom DevLabs support.
