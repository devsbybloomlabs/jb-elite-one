---
title: Spotlight (Marketing)
summary: Using BloomEngage and BloomConnect inside JB Elite, working the leads queue, website inquiries and watching usage credits.
roles: sales_manager, sales_rep, ceo
primary: sales_manager
---
The **Marketing** tab brings JB Elite's outreach tools into one place. BloomEngage runs outbound campaigns (including LinkedIn auto-messaging) and BloomConnect captures inbound leads and messages (WhatsApp, web forms). Leads from both tools, and from the JB Elite website, flow into Sales. The tab has four sections: **Campaigns**, **Inbound**, **Leads** and **Credits & licence**.

## How to open BloomEngage and see campaign results
1. Open **Marketing**. The **Campaigns** section opens first.
2. The BloomEngage panel loads BloomEngage inside the page. Sign in to BloomEngage there if it asks.
3. If the panel shows "BloomEngage didn't load in the frame", click **Retry**, or click **Open in new tab** to use it in its own browser tab.
4. Below the panel, the **Campaign results** table shows each campaign's **Channel**, **Status**, **Started** date and its **Sent**, **Delivered**, **Replies**, **Leads** and **Credits used** counts.

Campaign statuses come from BloomEngage (for example active or paused). You create and edit campaigns in BloomEngage itself.

## How to see inbound messages from BloomConnect
1. Open **Marketing** > **Inbound**.
2. The BloomConnect panel shows its chat inbox. Use **Reload** if it looks stale, or **Open in new tab**.
3. The **Recent inbound** table lists who wrote (**From**), the **Channel** (WhatsApp, Web form and so on) and the **Message**.
4. The **Synced to** column shows where the message went. A customer name means it matched a known customer; click it to open the customer. A status badge means it matched no customer and waits in the leads queue; click the badge to go to **Leads**.

BloomConnect replies also reach the **Inbox**, so the team can answer them with the rest of customer email.

![Marketing > Leads, Matched: leads attached to a customer automatically](img/marketing-1.jpg)

## How leads reach Sales automatically
When a lead or reply arrives from BloomEngage or BloomConnect, JB Elite tries to match it to a customer by the contact's exact email, then by email domain (free mail such as Gmail never counts), then by phone.
- Matched: it is logged as an activity on the customer. If the customer has no open deal, a lead-stage opportunity is opened for the account owner. It shows under the **Matched** filter in **Leads** for reference.
- Not matched: it waits in **Leads** under **To review** for a person to decide.

## How website inquiries are handled
Contact and RFQ forms sent from the JB Elite website enter the same flow, with **Source** "Website".
- If the sender's email is exactly a contact's email on a customer, the inquiry attaches to that customer straight away and sales managers get a notification that links to the customer.
- Anyone else waits in **Leads** under **To review**, and sales managers get a "New website ... to review" notification. If the sender's email domain or phone matched a customer, the lead shows **Possible match** with that customer's name.
- The sender gets an automatic "we received your message" email.

Website senders are not verified, so a domain or phone match is never attached on its own. A person checks it first. Who is notified and the form's limits are a PLACEHOLDER rule your admin confirms before go-live.

## How to attach a possible-match lead to the customer
1. Open **Marketing** > **Leads**. **To review** is selected.
2. Find the lead with **Possible match** under its status. Click the customer name to check it is really the same company.
3. If it is, click **Attach**. The lead becomes **matched**, is logged on the customer and, if the customer has no open deal, opens a lead-stage opportunity.
4. If it is not the same company, use **Convert** or **Discard** instead.

## How to convert a lead into a new customer
1. Open **Marketing** > **Leads** and find the lead under **To review**. Use **Search leads** to search by name, email, company or campaign.
2. Click **Convert**.
3. Check **Customer name** (it starts as the lead's company) and pick the **JB Elite company** that will own the account.
4. Click **Convert to customer**.

This creates a prospect customer in Sales, adds the person as its contact and opens a lead-stage opportunity owned by you. A message confirms the new customer code.

## How to discard a lead
1. In **Leads**, click **Discard** on the lead.
2. Add a **Reason (optional)**, for example "spam" or "student enquiry".
3. Click **Discard lead**.

The lead stays on record under **Discarded**, so the same lead does not come back into the queue.

![Credits and licence](img/marketing-2.jpg)

## How to check credits and the run-out date
1. Open **Marketing** > **Credits & licence**.
2. The tiles show **Credits left**, **Used this month** (against the monthly allowance), **Projected run-out** and the **Reload pack** size and price.
3. The **Usage** card shows the average a month, use to date by product, the **Warning level** and whether the warning was already sent this month.
4. The **Licence** card confirms the lifetime licence for BloomConnect and BloomEngage. Only usage credits are reloaded; there is no subscription to renew.

When use passes the warning level, an amber banner says "Plan a reload", and sales managers get one notification a month. The starting credits, reload pack, price and warning level are a PLACEHOLDER rule (shown with a **PLACEHOLDER** badge) until JB Elite confirms them.

## What the lead statuses mean
| Status | Filter | Meaning |
|---|---|---|
| pending | To review | Matched no customer. Waits for someone to attach, convert or discard it. |
| matched | Matched | Linked to an existing customer, automatically or by **Attach**. |
| converted | Converted | Turned into a new prospect customer with **Convert**. |
| discarded | Discarded | Rejected. Kept on record so it does not return. |

Use **All** to see every lead. The table can be downloaded with the **CSV** or **Excel** buttons above it.

## FAQ
### Why don't I see the Attach, Convert or Discard buttons?
They only show on leads that are still **To review**, and only for people who can work marketing leads (sales reps and sales managers). The CEO has view-only access.

### Why did a website inquiry not attach to the customer even though the domain matches?
Website senders are unverified. Only an exact contact email attaches on its own. A domain or phone match shows as **Possible match** so a person can check it and click **Attach**.

### The BloomEngage or BloomConnect panel stays blank. What do I do?
Wait a few seconds (the tools take time to start), then click **Retry** or **Reload**. If it still does not load, click **Open in new tab**. You may need to sign in to the Bloom tool there.

### Someone else converted the lead I was looking at. What happened?
Two people cannot work the same lead. If it changed while you had it open, you see a message that the lead is already converted, matched or discarded. Refresh the list.

### What happens when credits run low?
Sales managers get a notice once a month after use passes the warning level. JB Elite pays for reload packs after the starting credits are used up. Talk to your Sales Manager about ordering a reload.

## Who to ask
- Which leads to convert or discard, and credit reloads: your Sales Manager.
- Problems signing in to BloomEngage or BloomConnect, or wrong credit figures: your super admin or Bloom DevLabs support.
