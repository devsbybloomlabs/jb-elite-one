# Admin guide: Inventory (sidebar "Inventory")

Stock by location, free versus reserved quantity, movements, adjustments, transfers and reorder alerts.

Roles: the `inventory` module is LEAD for Purchasing Manager, WORK for Purchasing Officer, VIEW for Sales, Logistics and Service roles, CEO level for the CEO.

How-to for users: [Inventory guide](../help-center/inventory.md).

## Stock
- **Route:** `/inventory` (tab "Stock").
- **Roles:** view for all roles above; Adjust and Transfer need `inventory` edit (Purchasing Manager and Officer).
- **Module:** `inventory`
- **Code:** `backend/app/modules/inventory/router.py` (`/api/inventory`), `stock.py`, `frontend/src/pages/inventory/Inventory.jsx`
- **What:** per SKU and location: on hand, reserved, free (on hand minus reserved), reorder point, safety stock, unit cost. Locations are warehouses with a country (PH, TH, SG, US); the country filter limits the list.
- **Workflow:** count or damage, then **Adjust** (with a reason); **Transfer** between locations. Both write movements and the audit log.
> **Warning** Stock changes only go through `inventory/stock.py` (atomic reservations). Do not edit stock rows in the database by hand; the reservation counters will drift.

## Movements
- **Route:** `/inventory/movements`.
- **Roles:** same as Stock.
- **Module:** `inventory`
- **Code:** `GET /api/inventory/movements`, `frontend/src/pages/inventory/Inventory.jsx` (Movements)
- **What:** the ledger of stock changes: receipt, issue, transfer in, transfer out, adjustment, reserve, release. Each row shows the user and the reference (quotation, purchase order, shipment).

## Reorder alerts
- **Route:** `/inventory/alerts`.
- **Roles:** same as Stock.
- **Module:** `inventory`
- **Code:** `GET /api/inventory/alerts`, `inventory/stock.tier`, `backend/app/modules/purchasing/receiving.py` (`reorder_sweep`)
- **What:** free stock at or below safety stock (or zero) is **urgent**; at or below the reorder point is **standard**.
- **Automations:** `reorder_sweep` runs at 07:30 and 13:30: it raises low-stock alerts and automatic purchase requests ([purchasing.md](purchasing.md)). `reservation_expiry` (hourly at :05) releases stock reserved for draft or sent quotations after `reservation_hold_days`.

## How stock arrives and leaves
- In: receiving goods against a purchase order ([purchasing.md](purchasing.md)).
- Reserved: a quotation reserves stock ([sales.md](sales.md)); accepting the order keeps it reserved for the sales order.
- Out: dispatching a shipment issues stock ([logistics.md](logistics.md)). An order line short of stock waits ("waiting for stock") and shows on Logistics and Purchasing.

## Rules (PLACEHOLDER until confirmed)
`reservation_hold_days` (14) and the stock levels themselves. Reorder points and safety stock come from the item data (import: Super Admin > Data import > Inventory, [system.md](system.md)).

## Import
Bulk-load inventory from Super Admin > Data import (template columns come from `backend/app/importers/schemas.py`). Imports can be undone per batch, see [system.md](system.md#data-import).
