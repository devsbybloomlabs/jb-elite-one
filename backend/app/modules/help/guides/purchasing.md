---
title: Sourcing (Purchasing)
summary: How to raise and approve purchase requests, get supplier quotes, create and approve purchase orders, log supplier updates, receive goods, match supplier invoices and read supplier scorecards.
roles: purchasing_manager, purchasing_officer, finance_manager, logistics_manager, ceo, super_admin
primary: purchasing_manager, purchasing_officer
---
The **Purchasing** tab covers buying from suppliers, from request to goods received and invoice matched. Its sections are **Requests**, **Supplier RFQs**, **Purchase orders**, **Invoices**, **Lead times** and **Scorecards**.

## How a purchase starts
Purchase requests come from three places, shown in the **Source** column:
- **manual**: a person raised it.
- **sales order**: a customer order was short of stock when the PO was recorded.
- **reorder**: low-stock alerts, raised automatically twice a day.

## How to raise a purchase request
1. Open **Purchasing** > **Requests** and click **New request**.
2. Choose the **Company** and, if it matters, **Needed by**.
3. For each part, search by SKU or description and set the quantity. Click **Add item** for more lines.
4. Add a **Note** and click **Save**. The request opens.

The list shows **Open** requests by default. Switch to **Waiting for approval**, **Ordered** or **All** in the status filter.

## How to approve or reject a purchase request
Purchasing managers approve requests before anything is bought.
1. Open the request from **Purchasing** > **Requests** (filter **Waiting for approval**).
2. Check the items, source and needed-by date.
3. Click **Approve**, or type a reason in **Comment (required to reject)** and click **Reject**.

Every submitted request also waits in **Sign-off Desk** (type **Purchase request**), so you can decide it there instead. Deciding in either place decides it once; the request shows its **Sign-off** status. A request the Purchasing Manager raises personally needs no sign-off. Who signs off is the **Purchase requests** row of the authority matrix (a PLACEHOLDER).

This step can be set to automatic by your admin (a PLACEHOLDER rule), in which case requests arrive already approved.

## How to request supplier quotes (RFQ)
1. Open an approved request and click **Request supplier quotes**.
2. Tick the suppliers to ask. Each shows its country and standard lead time.
3. Click **Email RFQ**. Each supplier gets the item list by email and the RFQ opens.
4. When a supplier replies, click **Enter quote** next to them, choose the **Currency** and copy each **Unit price** and **Lead (days)** from their email. Tick **Supplier declined** if they won't quote. Click **Save**.
5. The **Side-by-side comparison (PHP at BSP rate)** shows each offer converted to pesos. A trophy marks the lowest price per item, a lightning bolt the fastest, and **best total** the cheapest complete offer.
6. Click **Award** next to the supplier you choose. A draft purchase order is created for them.
7. If every supplier declines or the need changes, click **Cancel RFQ** and give a reason. The request goes back to approved, so you can ask other suppliers or order directly. Cancelling a purchase order does the same for its request.

## How to order directly without an RFQ
For small orders you can skip the RFQ.
1. Open an approved request and click **Order directly**.
2. Choose the **Supplier** and **Currency**, and enter the unit price for each line.
3. Click **Create draft PO**.

Orders above PHP 100,000 need a supplier RFQ first. That limit is a PLACEHOLDER rule your admin will confirm.

![Purchase orders](img/purchasing-1.jpg)

## How to submit a purchase order for approval
1. Open the draft from **Purchasing** > **Purchase orders** and check the lines and prices.
2. Click **Submit for approval**. The status becomes pending approval.
3. Approvers decide in **Sign-off Desk**, following the authority matrix by amount in PHP: the Purchasing Manager up to PHP 50,000, then the Finance Manager up to PHP 500,000, then the CEO above that. These bands are PLACEHOLDERs.
4. If rejected, the PO goes back to draft with the approver's note. Fix it and submit again.

A person always approves purchase orders unless your admin sets this step to automatic.

## How to send a purchase order to the supplier
1. Open the approved PO and click **Send to supplier**. It is emailed to the supplier and the status becomes sent.
2. Approved POs can also be sent automatically if your admin turns that on.

## How to log a supplier update or new delivery date
1. Open the PO and click **Log supplier update**.
2. If the supplier changed the date, set **New committed date (if changed)**.
3. Summarise **What the supplier said** and click **Save**.

A new date moves the ETA of any customer order waiting on this PO, and the next customer update reflects it. Updates are listed under **Supplier updates**.

## How to receive goods against a purchase order
1. Open the PO and click **Receive goods**.
2. For each line, enter the **Qty** that arrived and choose the **Location** it went to. Lines already fully received are hidden.
3. Click **Receive**.

Stock goes up straight away and is reserved for any customer order waiting on it. A partly received PO shows partially received until the rest arrives. Lines show **on time** or how many **days late** against the committed date.

## How to record and match a supplier invoice
1. Open the PO and click **Record supplier invoice**.
2. Enter the **Invoice number**, **Invoice date**, and the quantity and price for each line from the invoice.
3. Click **Check and save**. The invoice is matched against the PO and the goods received (three-way match).
4. A matched invoice is ready for Finance. A flagged one lists its issues (for example more billed than received, or a price difference).
5. A Purchasing Manager can click **Accept variance** and give a **Reason** (for example "Freight surcharge agreed by email") when the difference is agreed.

**Purchasing** > **Invoices** lists all supplier invoices. Filter by **Flagged**, **Matched** or **Accepted with variance**. The price tolerance (1% by default) is a PLACEHOLDER.

![Supplier scorecards and open supplier flags](img/purchasing-2.jpg)

## How to check supplier lead times and scorecards
- **Purchasing** > **Lead times** shows each supplier's standard lead time, deliveries, on-time share and average days late, from goods receipts.
- **Purchasing** > **Scorecards** scores each supplier on **Delivery**, **Pricing** and **Support**, with a band (A, B or C).
- The **ETA buffer** column shows extra days added to customer delivery estimates for orders waiting on a supplier that is often late.
- **Open supplier flags** at the top lists recurring late or defective deliveries. Purchasing managers are notified once per flag. A manager clicks **Resolve** and records **What was agreed with the supplier**.

Scorecard weights and flag rules are PLACEHOLDERs until JB Elite confirms its criteria. If you have Radar access, customer scorecards appear below the supplier table.

## What the statuses mean
| Status | Meaning |
|---|---|
| submitted | Purchase request waiting for a manager. |
| approved | Request approved and ready to source, or PO approved and ready to send. |
| rejected | Request turned down, with a reason. |
| rfq | Request sent to suppliers for quotes. |
| ordered | A purchase order was created for the request. |
| draft | PO created, not submitted yet (or sent back after a rejection). |
| pending approval | PO waiting in the approval chain. |
| sent | PO emailed to the supplier. |
| partially received | Some of the goods have arrived. |
| received | Everything has arrived. |
| cancelled | PO cancelled with a reason. |

Supplier RFQ replies show requested, quoted or declined. Supplier invoices show matched, discrepancy (flagged) or accepted with variance.

## FAQ
### Why can't I order directly?
The request must be approved first, and orders above the RFQ limit (PHP 100,000 by default) need supplier quotes.

### Why can't I award a supplier?
A supplier can only be awarded once they have quoted every item on the RFQ. An RFQ can only be awarded once.

### Who can cancel a purchase order?
Purchasing managers, before goods are received. Open the PO, click **Cancel** and give a reason.

### Where does a short customer order show up?
As a purchase request with source "sales order". The PO created from it links back to the customer order waiting on it.

### Why is an invoice flagged when the supplier billed the right amount?
It may bill items that were not received yet. Receive the goods first; the match is checked again.

## Who to ask
- Approvals, suppliers and cancellations: your Purchasing Manager.
- Large purchase approvals and invoice payment: your Finance Manager.
- Something looks broken: your super admin or Bloom DevLabs support.
