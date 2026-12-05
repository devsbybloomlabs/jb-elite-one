# Admin guide: Purchasing (sidebar "Purchasing")

Purchase requests, supplier RFQs, purchase orders, receiving, supplier invoice matching, lead times and scorecards.

Roles: the `purchasing` module is LEAD for Purchasing Manager, WORK for Purchasing Officer, VIEW for Finance Manager and Logistics Manager, CEO level for the CEO.

How-to for users: [Purchasing guide](../help-center/purchasing.md).

## Requests
- **Route:** `/purchasing`, detail at `/purchasing/requests/:id`.
- **Roles:** Purchasing Manager and Officer; deciding needs `purchasing` approve (Purchasing Manager).
- **Module:** `purchasing`
- **Code:** `backend/app/modules/purchasing/router.py` (`/api/purchasing`), `frontend/src/pages/purchasing/Requests.jsx`
- **What:** purchase requests raised by staff, by the reorder sweep or from a short customer order.
- **Approvals:** the request step is a plain approve or reject by a user with `purchasing` approve (reject needs a reason). It does not use the authority matrix. The `purchasing_steps` rule can set it to automatic (`request_approval`).

## Supplier RFQs
- **Route:** `/purchasing/rfqs`, detail at `/purchasing/rfqs/:id`.
- **Roles:** Purchasing Manager and Officer.
- **Module:** `purchasing`
- **Code:** `router.py` (`/rfqs`), `frontend/src/pages/purchasing/Rfqs.jsx`
- **What:** an approved request goes to one or more suppliers; quotes are entered per supplier and one is awarded. `rfq_required_above_php` (default 100,000) sets when an RFQ is required before ordering directly.

## Purchase orders
- **Route:** `/purchasing/orders`, detail at `/purchasing/orders/:id`.
- **Roles:** Purchasing Manager and Officer; cancel needs `purchasing` approve.
- **Module:** `purchasing`
- **Code:** `router.py` (`/orders`, `/orders/{pid}/submit|send|supplier-update|cancel`), `service.py`, `receiving.py`
- **What:** draft, pending approval, approved, sent, partially received, received, cancelled. Supplier delivery dates and updates are logged against the PO and feed Logistics.
- **Approvals:** **Submit** raises a `purchase` approval by PO total in PHP: up to 50,000 Purchasing Manager, up to 500,000 Finance Manager, above that CEO (placeholder matrix). `purchasing_steps.po_approval = auto` skips it. Sending the PO is manual by default (`send_po`).
- **Automations:** `supplier_performance_check` (Mondays 06:15) flags suppliers with repeated late or defective deliveries; `delay_check` (hourly :45, Logistics) flags missed supplier commitments ([logistics.md](logistics.md)).

## Invoices
- **Route:** `/purchasing/invoices`.
- **Roles:** Purchasing Manager and Officer, Finance Manager (view).
- **Module:** `purchasing`
- **Code:** `backend/app/modules/purchasing/receiving.py` (`/orders/{pid}/receipts`, `/orders/{pid}/invoices`, `/invoices/{iid}/accept-variance`)
- **What:** goods are received against the PO (stock increases), then the supplier invoice is three-way matched (PO, receipt, invoice) within `three_way_match_tolerance` (qty 0, price 1.0%). Outside tolerance it is flagged; accepting the variance needs `purchasing` approve.
- **Workflow:** matched invoices flow to Payables in [finance.md](finance.md).

## Lead times
- **Route:** `/purchasing/lead-times`.
- **Roles:** Purchasing Manager and Officer.
- **Module:** `purchasing`
- **Code:** `GET /api/purchasing/lead-times`, `supplier_intel.py` (delay buffers)
- **What:** actual lead times by supplier, with delay buffers from `delay_buffer_policy` used when quoting customers.

## Scorecards
- **Route:** `/purchasing/scorecards`.
- **Roles:** Purchasing Manager and Officer; CEO, Sales and Service managers can read supplier scorecards through [Intelligence](intelligence.md) (unconfirmed which pages).
- **Module:** `purchasing`
- **Code:** `supplier_intel.py` (`/scorecards`, `/supplier-flags`, `/supplier-flags/{fid}/resolve`), `frontend/src/pages/purchasing/Scorecards.jsx`
- **What:** supplier scores per `scorecard_criteria`; flags per `supplier_flag_policy`, resolved by a Purchasing Manager.

## Rules (PLACEHOLDER until confirmed)
`purchasing_steps`, `three_way_match_tolerance`, `delay_buffer_policy`, `supplier_flag_policy`, `scorecard_criteria`, and the `purchase` chain in `authority_matrix` ([system.md](system.md#authority-matrix)).

## Related
- Receiving updates stock: [inventory.md](inventory.md). Payment of supplier invoices: [finance.md](finance.md).
