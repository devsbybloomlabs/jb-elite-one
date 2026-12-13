---
title: Service Bay (Service)
summary: Service tickets and SLA clocks, AI troubleshooting, dispatch, work orders with GPS check-in, after-work reports, preventive maintenance, service contracts, machine data and the engineer's My jobs.
roles: service_manager, service_engineer, ceo, super_admin
primary: service_manager, service_engineer
---
The **Service** tab handles every machine problem from the first report to the fix. Service Managers see **Tickets**, **Dispatch and map**, **Work orders**, **PM and contracts**, **Metrics**, **Machines** and **Assistant**. Engineers see **My jobs**, **Tickets**, **Work orders** and **Assistant**, and only their own jobs.

![Service tickets with SLA status](img/service-1.jpg)

## How to open a service ticket
1. Open **Service** > **Tickets** and click **New ticket**.
2. Type in **Find customer**, then choose the **Customer** and the **Machine** (or **Not machine specific**).
3. Enter a **Subject** and **Description** (what the customer reported, error codes, when it started).
4. Set the **Priority** and **Received by** (Phone or walk-in, Email, Client portal).
5. Click **Open ticket**. The SLA clock starts now.

Tickets from Teams, email and the client portal arrive here on their own.

## How to reply to a customer
On the ticket, write in **Add a note** and tick **Share with the customer in the portal**, then click **Send reply**. Notes without the tick stay inside JB Elite. Customer replies from the portal show in the same list, marked (customer), and the assigned engineer is notified.

## What the SLA clock shows
Each open ticket shows a chip such as "SLA 3h left" or "SLA breached 2h ago". Green is on track, amber is at risk (three quarters of the window used, or an hour or less left), red is breached. Before the first response the clock counts to **Response due**; after it, to **Resolution due**. Changing the priority recomputes the deadlines, and customers on a premium contract get faster SLAs. The SLA hours per priority are a PLACEHOLDER rule the admin sets before go-live.

## How to use AI troubleshooting suggestions
1. Open a ticket. The **AI troubleshooting** card shows **Likely causes**, **Suggested steps**, **Similar past tickets** (with how they were fixed) and **Manuals and notes**.
2. Click **Suggest steps** (or **Re-run**) to refresh them after new details.

The suggestions are a starting point. Check them before acting; the engineer decides. For any fault, you can also ask **Service** > **Assistant**: describe the symptom, add a **Machine serial (optional)** and click **Ask**. Answers list their **Sources**.

## What possible false urgency means
If a ticket is marked high or critical but the machine's history suggests it is not, the AI shows **Possible false urgency** with its reason. It never lowers the priority itself. A Service Manager reviews it in **JB AI** (the **AI review queue**, link **Open AI reviews**) and clicks **Approve** or **Reject**. If approved, the priority drops to normal.

## How to dispatch an engineer
1. Open the ticket. The **Dispatch** card ranks engineers by skill, distance and open jobs, with their certifications and reasons. The top available one is marked **best match**. Engineers with more open jobs than the dispatch guide (5, a PLACEHOLDER) show **Busy** and rank lower, but you can still assign them; only leave or an absence makes an engineer unavailable.
2. Click **Assign** on the best match.
3. To choose someone else, or when nobody is available, click **Assign** on that engineer, write a **Reason** and click **Assign anyway**. The reason is kept in the audit log.
4. Click **Schedule work order**, choose the **Type** (Repair, Preventive maintenance, Installation), **Start**, **End** and **Notes for the engineer**, and click **Schedule**.

**Dispatch and map** shows where engineers are, who is free, tickets **Waiting for dispatch** and the **SLA watch** list.

![The Dispatch card on a ticket: engineers ranked with their reasons and Assign](img/service-4.jpg)

## How to check in on site
1. Open **Service** > **My jobs** and tap the work order. Click **On my way** when you leave.
2. At the site, under **Check in on site**, allow location (**Get my location**) and take an arrival photo (**Take or choose a photo**).
3. Click **Check in**. The repair clock starts and dispatch sees you on site.

![An engineer's My jobs](img/service-2.jpg)

Your distance from the site is recorded. The allowed check-in radius is a PLACEHOLDER rule (500 m for now).

## How to file the after-work report
1. On the work order, fill in the **After-work report**: **Findings**, **Actions taken**, **Root cause** and **Severity** (Minor, Major, Critical).
2. Click **Add part** for each part used and set the quantity.
3. Tick **The machine is fixed (resolves the ticket)**, or untick it and describe the **Follow-up needed**.
4. Enter the **Customer sign-off name**, optionally **Repair finished** and photos, and click **File report**.

Filing completes the work order. A fixed repair or PM also sets the machine's next PM date.

![PM and contracts: preventive maintenance schedule](img/service-3.jpg)

## How to manage preventive maintenance
1. Open **Service** > **PM and contracts** and use **Due within** (21, 60 or 180 days).
2. For a machine coming due, click **Open work order** to book the visit and **Prepare quote** for the PM parts kit.
3. Click **Edit** to change the next due date or interval.

The parts quotation goes to a person for approval before it reaches the customer (Service Manager, Sales Manager above the limit). PM intervals and quote routing are PLACEHOLDER rules.

## How to create or renew a service contract
1. In **PM and contracts** > **Service contracts**, click **New contract**, choose the customer, **Machines covered**, **Tier** (Standard or Premium), dates, **Contract value** and **PM every (days)**, then **Create contract**.
2. Use **Expiring** to see contracts ending within 30, 60 or 90 days. A **renewal due** badge appears ahead of the end date.
3. Click **Renew**, set the new dates and value, and click **Renew contract**. **Cancel** ends coverage and pauses PM schedules that relied on it.

## How to use machine data and remote diagnosis
1. Open **Service** > **Machines**. **Fleet health** ranks machines by risk.
2. Open a machine, choose the **Source** (USB stick or Equipment interface) and click **Upload data** to load its export.
3. Read **Fault analysis** (PPJ, jams, top alarms), **Parts lifecycle** and **Recommendations**.
4. Under **Remote diagnosis**, click **Run diagnosis**, then **Attach to ticket**. It says **Remote fix likely, no visit needed** or **Site visit needed**.

## What the statuses mean
| Status | Meaning |
|---|---|
| Open | New ticket, not yet looked at |
| Triaged | Checked by a manager, waiting for an engineer |
| Assigned | Engineer chosen |
| In progress | Work has started |
| On hold | Paused (waiting for parts or the customer) |
| Resolved | Fixed; can still be reopened |
| Closed | Finished |
| Cancelled | Not needed |
| Scheduled | Work order booked |
| En route | Engineer on the way |
| On site | Engineer checked in |
| Completed | Report filed |

## FAQ
### Why can't I see the Dispatch card?
Only Service Managers dispatch, and only while the ticket is open, triaged, assigned or on hold.

### Why does reopening a ticket matter?
**Reopen** counts against the first-time fix rate on **Metrics**, so add a note explaining why.

### Why is the Check in button greyed out?
You need both your location and an arrival photo. Allow location for this site in your browser.

### Can I schedule a work order for another engineer?
No. Engineers book only for themselves; Service Managers schedule, reschedule and cancel for anyone.

### Does the AI change tickets on its own?
No. It suggests steps and flags possible false urgency. A person decides, and price quotes always need approval.

## Who to ask
Your Service Manager for dispatch, priorities, PM and contracts. Your Sales Manager for parts quotations above the service limit. For system problems, your super admin or Bloom DevLabs support.
