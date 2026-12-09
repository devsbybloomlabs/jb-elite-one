---
title: Fieldwork (Field Sales)
summary: How to plan and check in to customer visits, record meetings with consent, confirm AI minutes, and use the heat map, PO matching and targets.
roles: sales_manager, sales_rep, ceo, super_admin
primary: sales_rep, sales_manager
---
The **Fieldwork** tab is for customer visits and the results they bring. Its sections are **Visits**, **Heat map**, **PO matching** and **Targets**. It works on a phone browser, so you can check in on site.

![Fieldwork: today's and upcoming visits](img/field-sales-1.jpg)

## How to plan a customer visit
1. Open **Fieldwork** > **Visits** and click **Plan visit**.
2. Type part of the customer's name or code in **Search by name or code**, then pick the **Customer**.
3. Set **When** and a short **Purpose** (for example "Change kit trial follow-up").
4. Sales managers can choose a **Rep (optional)** to plan the visit for someone on their team. Leave it empty to plan it for yourself.
5. Click **Plan visit**.

Visits must be planned within a year of today. Today's visits and any visit in progress show at the top under **Today and in progress**.

## How to start a walk-in visit
1. On **Fieldwork** > **Visits**, click **Start visit now**.
2. Search and pick the **Customer**, add a **Purpose**, and click **Start**.
3. The visit opens so you can check in straight away.

## How to check in on site with a photo and GPS
1. Open the visit (tap its card under **Today and in progress**, or its row in the list).
2. Under **Check in**, step **1. Location**: allow location access when the browser asks. You see "Got your position" with its accuracy. Tap **Refresh** if the accuracy is poor, or **Get my location** if it did not start.
3. Step **2. Arrival photo**: tap **Take or choose a photo**. On a phone this opens the camera.
4. Tap **Check in**.

The system compares your position with the customer's map pin:
- **at site** (green) means you were within the check-in radius (500 m by default).
- **off site** (red) means you were further away. The check-in is still saved, but it is flagged with the distance for your manager.
- **pin set** (blue) means the customer had no map pin yet. Your first accurate check-in places them on the map.

The radius is a PLACEHOLDER rule your admin will confirm. If location is blocked, allow location for this site in your browser settings and try again.

## How to record a meeting with customer consent
You can only record a meeting if the customer agrees.
1. After checking in, go to **Meeting record** on the visit.
2. Ask the customer, then tick **The customer agreed to this meeting being recorded.**
3. Tap **Record meeting** and allow the microphone. Tap **Stop** when the meeting ends. Or use **Upload recording** to send an audio file from your phone.
4. The recording is transcribed and the AI drafts minutes of the meeting.

No recording? Type what was discussed in **Notes (instead of, or as well as, a recording)** and tap **Draft minutes from notes**.

## How to review and confirm the AI minutes
The AI drafts **Minutes of meeting** with a summary, action items, quotation requests and forecast signals. Nothing happens until you confirm.
1. Read the **Summary** and fix anything wrong.
2. Under **Action items**, edit the text, choose the owner (**Me (task)** or **Logistics**) and set how many days until it is due. Use **Add action** or the bin icon to add or remove items.
3. Under **Quotation requests (become pipeline opportunities)**, check the title and items (written as "SKU x qty, comma separated").
4. Under **Forecast signals (saved for sales forecasting)**, set the period for each signal.
5. Tap **Save draft** to keep working later, or **Confirm and create follow-ups** when it is right.

Confirming creates the tasks, new pipeline opportunities and forecast signals, listed under **Created from this visit**. If the AI spots instructions hidden in the transcript, it warns you and does not act on them. **Next best actions** are suggestions only.

## How to check out or cancel a visit
- To finish a visit, open it and tap **Check out**. Confirming the minutes also completes the visit.
- To cancel a planned visit, open it, tap **Cancel visit**, enter a **Reason** and tap **Cancel visit**. Only the rep or a sales manager can cancel.

![Customer heat map with territories and missed opportunities](img/field-sales-2.jpg)

## How to use the heat map
1. Open **Fieldwork** > **Heat map**.
2. Choose what the heat shows: **Revenue (12m)**, **Visits (90d)** or **Missed opportunities**.
3. Filter by territory (**All territories**) or country (**All countries**).
4. Click a dot to see the customer's revenue, visits, penetration and any flags, then **Open customer**.

Dot size is 12-month revenue, colour is territory, and a red ring marks a flagged account. The **Territories** panel sums each territory. The **Missed opportunities** panel lists flagged accounts and why (for example a top customer with no recent visit, open quotations with no visit, or equipment due for replacement). The flag rules are PLACEHOLDERs.

## How to create a territory (sales managers)
1. On **Fieldwork** > **Heat map**, click **New territory**.
2. Enter a **Name**, choose the **Company** and the owner **Rep**.
3. Search and tick the customers to include, then click **Save**.

A customer can be in one territory only, so adding it here moves it out of any other territory. To remove a territory, click the bin icon next to it and confirm **Remove territory**. Its customers become unassigned; history is not affected.

## How to read PO matching (worked vs windfall)
**Fieldwork** > **PO matching** compares customer POs from the last 12 months with the visits and forecasts behind them.
- **Worked**: a visit, forecast signal or deal owner's work came before the PO within the match window (90 days by default, a PLACEHOLDER).
- **Windfall**: the PO arrived with nothing logged before it. The sales manager is notified.

The **Behind it** column links the visits that count. Sales managers can click **Run matching** to refresh, and **Correct** to change a deal type with a reason (for example a phone campaign that never logged a visit). A correction is kept when matching runs again; choose **Automatic (remove my correction)** to undo it.

## How to check targets and commission forecast
1. Open **Fieldwork** > **Targets**.
2. Pick **This month**, **Last month**, **This quarter** or **This year**.
3. Each rep row shows **Target**, **Actual** (with windfall), **Progress**, **Weighted pipeline**, **Commission earned** and **Commission forecast**.

Targets, commission rates and the windfall treatment are PLACEHOLDERs until JB Elite's rulebook is confirmed.

## What the statuses mean
| Status | Meaning |
|---|---|
| planned | Scheduled, not checked in yet. |
| checked in | The rep is on site (or was) and can record the meeting. |
| completed | Checked out, or the minutes were confirmed. |
| cancelled | Cancelled with a reason. |

Minutes show **draft** (AI or edited, not confirmed), **confirmed** (follow-ups created) or **failed** (the AI could not draft them; type notes and try again).

## FAQ
### Can I check in if I'm not at the customer's address?
Yes. The check-in is saved but flagged **off site** with the distance, and your manager sees it.

### The recording failed to transcribe. What now?
The recording is kept. Type notes and tap **Draft minutes from notes**, or write the minutes yourself.

### Can I change minutes after confirming them?
No. Confirmed minutes are locked because they already created tasks and opportunities. Update those records directly.

### Why can't I record or edit a visit?
Only the rep who owns the visit can check in, record and edit minutes. Managers can view it.

### Why do I see "pin set" instead of a distance?
The customer had no map location yet. Your check-in placed them on the map, so later visits are measured against it.

## Who to ask
- Visit planning, territories and matching corrections: your Sales Manager.
- Targets and commission: your Sales Manager or Finance Manager.
- Location, camera or app problems: your super admin or Bloom DevLabs support.
