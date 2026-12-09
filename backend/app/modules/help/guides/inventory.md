---
title: Stockroom (Inventory)
summary: How to check stock by location, read free versus reserved stock, adjust and transfer stock, follow movements and act on reorder alerts.
roles: purchasing_manager, purchasing_officer, sales_manager, sales_rep, logistics_manager, logistics_officer, service_manager, service_engineer, ceo, super_admin
primary: purchasing_manager, purchasing_officer
---
The **Inventory** tab shows live stock across JB Elite's warehouses and countries. Its sections are **Stock**, **Movements** and **Reorder alerts**. Everyone with Inventory access can look; the purchasing team can adjust and transfer stock.

![Stock by location: on hand, reserved and free](img/inventory-1.jpg)

## How to check stock for a part
1. Open **Inventory** > **Stock**.
2. Type a SKU or description in **Search SKU or description**.
3. Each row shows one part at one location with **On hand**, **Reserved**, **Free**, **Reorder at** and **Unit cost**.
4. Click a row to see the part across every location, what it is reserved for, and its recent movements.

To narrow the list, click a location card at the top (click it again to clear), choose a country in **All countries**, or click **Low stock only**.

## How free and reserved stock work
- **On hand** is what is physically in the location.
- **Reserved** is held for quotations and sales orders.
- **Free** is on hand minus reserved: what you can still promise.

Stock is reserved the moment a quotation is saved, so two reps can't promise the same units. Quotation reservations are released when the quotation is lost or after the hold period (14 days by default, a PLACEHOLDER rule your admin will confirm). When the customer's PO is recorded, the reservation moves to the sales order and no longer expires. In the part detail, a reservation shows "until" a date for quotations and "(order)" for sales orders.

## How to adjust stock after a count or damage
1. Open **Inventory** > **Stock** and click **Adjust**.
2. Enter the **SKU** and choose the **Location**.
3. In **Change in quantity**, enter the difference: a positive number to add (found stock), a negative number to remove (damage, loss, count shortfall).
4. Enter a **Reason** (for example "Cycle count 28 Nov") and click **Save**.

You can't remove stock that is reserved: the system tells you how many are free. Every adjustment is logged with your name and reason.

## How to transfer stock between locations
1. Open **Inventory** > **Stock** and click **Transfer**.
2. Enter the **SKU**, choose **From** and **To**, and the **Quantity**.
3. Add a **Note** if useful, then click **Save**.

Only free stock can be transferred. The transfer shows as a transfer out and a transfer in on **Movements**.

## How to follow stock movements
1. Open **Inventory** > **Movements**.
2. Type an exact SKU, or choose a type in **All types**: receipt, issue, transfer in, transfer out, adjustment, reserve or release.
3. Each row shows when, the quantity (+ or -), the location, the reference (for example a quotation or purchase order) and who did it.

![Reorder alerts](img/inventory-2.jpg)

## How reorder alerts and automatic purchase requests work
1. Open **Inventory** > **Reorder alerts** to see parts running low.
2. Each part has a **Tier**:

| Tier | Meaning |
|---|---|
| urgent | Free stock is zero, or at or below the safety stock. |
| standard | Free stock is at or below the reorder point. |

Twice a day the system raises purchase requests for low parts automatically. You find them in **Purchasing** > **Requests** with the source "reorder". You can also raise a request yourself; see the Purchasing guide.

## How goods arrive in stock
Stock goes up when purchasing receives goods against a purchase order (**Purchasing** > **Purchase orders** > **Receive goods**). Received units are reserved straight away for any customer order waiting on them.

## FAQ
### Why is Free lower than On hand?
Some units are reserved for quotations or sales orders. Click the row to see what they are reserved for.

### Why don't I see the Adjust and Transfer buttons?
They are only for roles that can edit inventory (the purchasing team). Ask your Purchasing Manager.

### Why can't I remove or transfer stock?
You can only move free stock. If units are reserved, the quotation or order must release them first.

### A quotation's reservation disappeared. Why?
Quotation reservations expire after the hold period if no PO is recorded. Saving the quotation again reserves stock again if it is free.

## Who to ask
- Stock levels, counts, transfers and reorder points: your Purchasing Manager.
- Stock reserved for a customer: the sales rep on the quotation, or your Sales Manager.
- Something looks broken: your super admin or Bloom DevLabs support.
