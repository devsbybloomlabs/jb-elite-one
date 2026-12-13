---
title: Freight Hub (Logistics)
summary: How to follow a customer order from PO to delivery, dispatch shipments, track carriers, upload proof of delivery and record customer payments.
roles: logistics_manager, logistics_officer, sales_manager, sales_rep, purchasing_manager, finance_manager, ceo
primary: logistics_manager, logistics_officer
---
Logistics follows every customer order from the customer's PO through stock, shipping, delivery and payment. Open **Logistics** in the sidebar. It has three tabs: **Orders**, **Shipments** and **Payments**.

![Customer orders](img/logistics-1.jpg)

## How to find a customer order
1. Open **Logistics** > **Orders**.
2. Type an order number, customer name or customer PO in **Search order, customer or PO**.
3. Use the **Status** filter to narrow the list: **Open** (the default), **Waiting for stock**, **Ready to ship**, **In transit**, **Delivered** or **All**.
4. Click a row to open the order page.

The flag column shows **late**, **at risk**, **on time** or **delivered late** so you can spot problem orders without opening them.

## How to read the order page
The top of the order page shows its status and five milestones: **Customer PO**, **Stock reserved**, **Shipped**, **Delivered** and **Paid**. A green tick means the milestone is done.

Below that you will find:
- **Committed delivery** (the date promised to the customer) and **Originally committed**.
- **Supplier ETA**: when the items still on order should arrive, including any supplier delay buffer.
- **Paid** and **Total**, the **Quotation** it came from and **Last customer update**.
- The order lines with **Ordered**, **Reserved** and **Shipped** quantities. A line marked "waiting for stock" is still short.
- **Shipments**, **Payments**, **Procurement** (linked purchase requests and purchase orders, if you can see Purchasing) and a **Timeline** of everything that happened.

## How to dispatch a shipment
You can dispatch only items that are reserved in stock.
1. Open the order and click **Dispatch**.
2. In **Dispatch shipment**, set the **Ship qty** for each line. It cannot be more than the reserved quantity, and you can ship part of an order.
3. Enter the **Carrier / shipping line** and choose the **Mode** (courier, truck, air or sea).
4. Enter the **Tracking / B/L number** if you have it. Carrier tracking only works when this is filled in.
5. Click **Save**. Stock leaves the warehouse now, and the customer is notified.

The order moves to **partially shipped** or **shipped**.

![Shipments](img/logistics-2.jpg)

## How to update a shipment's status by hand
Use this when the shipping line or courier tells you the status by phone, email or portal.
1. Open the order and find the shipment under **Shipments**.
2. Click **Update status**.
3. Choose the **Status** (booked, in transit, at port, customs, out for delivery or exception), and fill in **Where** and **Note** if useful.
4. Click **Save**. The status history and the timeline update, and the customer is sent an update.

You cannot mark a shipment delivered here. Delivery needs proof of delivery (see below).

## How to refresh carrier tracking
Shipments with a tracking number show a **Carrier tracking** box with the latest carrier scans and the ETA.
1. Open the order and find the shipment.
2. Click **Refresh tracking** to ask the carrier for new scans.
3. If the carrier's ETA is after the committed date, you will see **Later than committed** and the order is flagged as at risk.

## How to read a carrier email with the AI
1. In the shipment's **Carrier tracking** box, click **Read carrier email**.
2. Fill in **From** (the carrier's address), **Subject** and paste the **Email text**.
3. Click **Read email**. The AI reads the status, scans and ETA.

What happens next:
- From a known carrier and the AI is confident: the update is applied straight away.
- From an unknown sender, or the AI is unsure: it goes to the logistics manager in **JB AI** > **AI review queue**.
- A "delivered" notice always goes to a person first, because delivery closes the order and invoices the customer.
- If the email mentions a different tracking number, nothing is applied.

## How to upload proof of delivery
1. Open the order and find the shipment.
2. Click **Upload proof of delivery**.
3. Enter **Received by** (who signed), the **Delivered on** date and attach the signed receipt or a photo (PDF or photo).
4. Click **Save**.

The shipment becomes **delivered**. When every shipment is delivered and every line is shipped, the order becomes **delivered** and Finance is told the order is ready to invoice.

## How to attach a shipping document
1. On the shipment, click **Attach document**.
2. Choose the **Type**: Delivery receipt, Packing list, Bill of lading or Commercial invoice.
3. Attach the file and click **Save**.

## How to send a customer update
Customers get an order update automatically every 5 days (the interval is a PLACEHOLDER rule the admin will confirm before go-live) and whenever the status changes. To send one now:
1. Open the order and click **Send customer update**.
2. If the order is waiting on a supplier and there is no new supplier news, the update repeats the last status ("status held").

The AI drafts the update. If it is not confident, the update waits in the **AI review queue** for a person to approve.

## How to record a customer payment on an order
Use this for a wire transfer the customer sent for this order (Logistics staff and Finance can do it).
1. Open the order and click **Record payment**.
2. Enter the **Amount**, choose the **Currency**, and enter the **Invoice number** and **Bank reference**.
3. Set **Received on** and attach the proof of transfer.
4. Click **Save**.

The payment is applied to the order's invoice in Finance. Payments in another currency count at the BSP rate of the day received. All payments appear in **Logistics** > **Payments**.

## What the statuses mean
| Status | Meaning |
|---|---|
| awaiting stock | Some items are not in stock yet; purchasing is getting them. |
| ready | Everything is reserved and can be dispatched. |
| partially shipped | Part of the order has left the warehouse. |
| shipped | Everything has been dispatched. |
| delivered | Every shipment has proof of delivery. |
| closed / cancelled | The order is finished or was cancelled. A logistics manager can **Cancel order** (with a reason) until something ships or is paid: its stock is released and open purchase requests for it are cancelled. |
| late | The order is past its committed date. |
| at risk | The supplier or carrier date now lands after the committed date. |

Shipment statuses are booked, in transit, at port, customs, out for delivery, exception and delivered.

## FAQ
### Why is the Dispatch button missing?
Nothing on the order is reserved yet, the order is already delivered, or your role can only view Logistics.

### Why is my order marked at risk?
An item is still short and the supplier's date, plus 3 days to dispatch, plus that supplier's usual delay (its delay buffer), lands after the date promised to the customer. A carrier ETA past the committed date does the same.

### Why didn't a carrier email mark the shipment delivered?
A delivery confirmation always goes to a person first. Ask your Logistics Manager to approve it in the **AI review queue**, or upload proof of delivery yourself.

### Who gets told when an order is late?
The Logistics Manager and Sales Manager get an urgent notification. If a supplier misses its date, the Purchasing Manager and Logistics Manager are told.

### Can I change the committed delivery date?
Not from this page yet. Ask your Logistics Manager.

## Who to ask
- Shipping, carriers and delivery: your Logistics Manager.
- Stock or supplier dates: your Purchasing Manager.
- Payments and invoices: your Finance Manager.
- System problems: your super admin or Bloom DevLabs support.
