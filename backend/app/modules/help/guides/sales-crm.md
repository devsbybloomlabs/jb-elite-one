---
title: Deal Room (Sales & CRM)
summary: How to manage customers and contacts, track deals in the pipeline, build and send quotations, get discount approvals and turn a customer PO into a sales order.
roles: sales_manager, sales_rep, ceo, super_admin
primary: sales_manager, sales_rep
---
The **Deal Room** tab holds your customers, the sales pipeline and quotations. Its sections are **Pipeline**, **Quotations**, **Customers** and **Equipment due**.

![Deal Room: the pipeline by stage](img/sales-crm-1.jpg)

## How to add a new customer
1. Open **Deal Room** > **Customers** and click **New customer**.
2. Fill in **Name**, **JB Elite company** (the JB Elite entity that sells to them), **Country**, **Industry**, **Quote currency** and **Payment terms (days)**.
3. Click **Save**. The customer page opens with a new customer code.

Search the list by name, code or industry in the search box. Click a row to open the customer.

## How to add a contact or decision-maker
1. Open the customer from **Deal Room** > **Customers**.
2. On the **Contacts** tab, click **Add contact**.
3. Enter **Name**, **Email**, **Phone** and **Job title**.
4. Tick **Decision-maker** if this person signs off purchases, and **Primary contact** if quotations should go to them by default.
5. Click **Save**. The primary contact shows a star in the list.

## How to record a customer's installed equipment
1. Open the customer and go to the **Installed equipment** tab.
2. Click **Record equipment** and enter **Serial number**, **Model**, **Manufacturer**, **Site / line**, **Installation date** and **Installer**.
3. If you know when the unit should be replaced or upgraded, set **Replace or upgrade by** and describe it in **Upgrade plan**.
4. Click **Save**.

**Deal Room** > **Equipment due** lists units due for replacement or upgrade in the **Next 6 months**, **Next 12 months** or **Next 2 years**. Click a row to open the customer and start a deal.

## How customers are grouped into territories
Territories group customers and give them an owner rep. A sales manager creates them on **Fieldwork** > **Heat map** with **New territory**. A customer belongs to one territory only: adding it to a new territory moves it out of the old one. See the Fieldwork guide for details.

## How to log a new opportunity or customer RFQ
1. Open **Deal Room** > **Pipeline** and click **New opportunity**.
2. Choose the **Customer** and type a **Title** (for example "Change kits for Line 3").
3. Add an **Estimated value** and **Currency** if you know them.
4. If the customer sent an RFQ, add the **Customer RFQ reference (optional)** and click **Add item** for each SKU and quantity they asked for.
5. Click **Save**. The deal appears in **Lead**, or in **RFQ received** if you added RFQ items.

Click **All deals** to switch to **My deals** (only yours). Each column shows its count and total value. Click a deal card to open its latest quotation, or the customer if there is no quotation yet.

![New quotation: items, discounts and the summary](img/sales-crm-2.jpg)

## How to create a quotation and reserve stock
1. Click **New quotation** on **Deal Room** > **Quotations**, or on the customer page.
2. Choose the **Customer**, the **Contact** (the primary contact by default) and, if it belongs to a deal, the **Deal (optional)**.
3. For each line, search the **Part** by SKU or description. You see the list price and how many are in stock.
4. Set **Qty**. Leave **Discount %** and **Price** empty to quote the approved list price.
5. Click **Add item** for more lines, and add **Notes for the customer** if needed.
6. Check the **Summary** panel for the estimated total, then click **Save and reserve stock**.

Prices come from the approved price list. Stock is reserved as soon as you save, so nobody else can promise the same units. If there is not enough stock, the line shows how many are reserved and how many are short, with a lead time. Reservations on a quotation are held for 14 days (a PLACEHOLDER rule your admin will confirm).

## How to request a discount approval
Any discount above the allowed limit, a price below list, or a part with no list price needs approval before the quotation can be sent. The **Summary** panel shows **Needs approval before sending** and the quotation shows the reasons.
1. Open the quotation and click **Request approval**. Its status becomes pending approval.
2. The approver (the Sales Manager for small discounts, the CEO for larger ones) decides in **Approvals**. You get a notification.
3. If approved, click **Send to customer**.
4. If rejected, the page shows the approver's note. Click **Edit**, change the terms, save, and click **Request approval** again.

Today any discount at all needs approval. The free discount limit and the approval bands are PLACEHOLDER rules your admin will set before go-live. A person always approves discounts; the AI never does.

## How to send a quotation to the customer
1. Open the quotation. It must be a draft within the price list, or approved.
2. Click **Send to customer**. It is emailed to the contact and gets a **Valid until** date (30 days by default).
3. The system sends follow-up reminders to the customer on days 3, 7 and 14 after sending. They show under **Follow-ups**. Some may be queued for a person to review first.

When you send a quotation that belongs to a deal, the deal moves to **Quoted**.

## How to turn a customer PO into a sales order
1. Open the sent quotation and click **Record customer PO**.
2. Enter the **Customer PO number** and **PO date**.
3. Click **Create sales order**. Reserved stock moves to the order and anything short raises a purchase request automatically.
4. The deal moves to **PO received**. If you have Logistics access the sales order opens; Logistics then handles delivery.

## How to mark a quotation lost
1. Open the quotation and click **Mark lost**.
2. Enter a **Reason** (for example "Lost on price to competitor") and click **Mark lost**. The reserved stock is released.

## What the statuses mean
| Status | Meaning |
|---|---|
| draft | Saved, stock reserved, not sent yet. A "needs approval" badge means a discount or price exception must be approved first. |
| pending approval | Waiting for the discount approver. It can't be edited or sent. |
| approved | Discount approved, ready to send. |
| rejected | The approver said no. Edit it and request approval again. |
| sent | Emailed to the customer, follow-ups running. |
| accepted | The customer's PO is recorded and a sales order exists. |
| lost | Marked lost by a person; stock released. |
| expired | Passed its valid-until date without a PO. |

Pipeline stages are **Lead**, **RFQ received**, **Quoted**, **PO received** and **Lost**.

## FAQ
### Why can't I edit a quotation?
Only draft and rejected quotations can be edited. Once it is pending approval, approved or sent, the terms are fixed. If the customer wants changes after sending, create a new quotation.

### Why does a line show "no list price"?
The part is not on the approved price list. Type a **Price**; the quotation will then need approval as a pricing exception.

### Why is the quote marked "PLACEHOLDER price list"?
The price came from a demo price list that JB Elite has not confirmed yet. Check the price before sending.

### Where do the follow-up emails come from?
The system sends them on a schedule after you send a quotation. The days (3, 7 and 14 by default) are a PLACEHOLDER rule.

### What is the Portal access tab on a customer?
It controls which of the customer's staff can use the JB Elite customer portal: approved email domains, access requests and portal users.

## Who to ask
- Discounts, pricing and deal questions: your Sales Manager.
- Stock or lead-time questions: your Purchasing team.
- Something looks broken: your super admin or Bloom DevLabs support.
