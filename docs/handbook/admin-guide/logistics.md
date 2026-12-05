# Admin guide: Logistics (sidebar "Logistics")

Customer orders from PO to delivery, shipments and carrier tracking, proof of delivery and customer payments received.

Roles: the `logistics` module is LEAD for Logistics Manager, WORK for Logistics Officer, VIEW for Sales Manager, Sales Rep, Purchasing Manager and Finance Manager, CEO level for the CEO.

How-to for users: [Logistics guide](../help-center/logistics.md).

## Orders
- **Route:** `/logistics`, detail at `/logistics/orders/:id`.
- **Roles:** Logistics Manager and Officer edit; others view.
- **Module:** `logistics`
- **Code:** `backend/app/modules/logistics/orders.py`, `router.py` (`/api/logistics`), `frontend/src/pages/logistics/Logistics.jsx`
- **What:** sales orders created when a quotation is accepted. Statuses: awaiting stock, ready, partially shipped, shipped, delivered. Each shows committed date, customer PO, totals and an at-risk badge.
- **Workflow:** check stock per line, change the committed date with a reason (`orders.change_committed_date`), send a customer update, dispatch.
- **Automations:** `customer_updates` (10:00) sends an order update every `customer_update_interval_days` (5) and on every status change. `delay_check` (hourly at :45) flags delayed orders and missed supplier commitments and notifies the owners.

## Shipments
- **Route:** `/logistics/shipments`.
- **Roles:** Logistics Manager and Officer.
- **Module:** `logistics`
- **Code:** `router.py` (`/orders/{sid}/shipments`, `/shipments/{shid}/status|pod|documents`), `tracking.py`
- **What:** dispatch (issues stock), manual status updates, proof of delivery (received by, date, file), attached documents (delivery receipt, packing list, bill of lading, commercial invoice).
- **Automations:** `courier_tracking_sweep` (hourly at :20) refreshes tracking for open shipments through adapters in `backend/app/integrations/couriers/`. The INT-07 E2E test can mark an old dev shipment delivered.
- **Approvals:** carrier emails are read with the `carrier_tracking` AI action (auto), but a carrier "delivered" always goes to a person, because delivery triggers invoicing ([finance.md](finance.md)).

## Payments
- **Route:** `/logistics/payments`.
- **Roles:** Logistics Manager and Officer.
- **Module:** `logistics`
- **Code:** `POST /api/logistics/orders/{sid}/payments`, `backend/app/modules/finance/hooks.py` (`record_customer_payment`)
- **What:** customer payments logged on an order (bank transfer, USD wire, check, cash, card, with proof). They post to the books only through `finance/hooks.py`, never directly.

## Rules (PLACEHOLDER until confirmed)
`customer_update_interval_days`, `delay_buffer_policy` ([purchasing.md](purchasing.md)). Lead times quoted to customers come from `lead_time_defaults` ([sales.md](sales.md)).

## Related
- The customer sees order status in the portal ([customer-portal.md](customer-portal.md)) and via the Teams agent ([client-support.md](client-support.md)).
- Shared code seams: `logistics/orders.change_committed_date`, `set_status`, `supplier_update_arrived`.

## Tips
> Search by customer PO or order number rather than scrolling: the dev database holds hundreds of test orders.
> A shipment's status can be forced by hand, upload proof of delivery as soon as the carrier confirms (a delivery feeds invoicing, see [finance.md](finance.md)).
