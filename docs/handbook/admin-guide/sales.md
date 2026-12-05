# Admin guide: Sales & CRM (sidebar "Sales & CRM")

Customers and contacts, the opportunity pipeline, price lists and quotations, equipment due for service or replacement.

Roles: the `sales` module is LEAD for Sales Manager, WORK for Sales Representative, CEO level for the CEO. Others cannot open it. Customer portal staff routes also use `sales` (see [customer-portal.md](customer-portal.md)).

How-to for users: [Sales & CRM guide](../help-center/sales-crm.md).

## Pipeline
- **Route:** `/sales` (tab "Pipeline").
- **Roles:** Sales Manager, Sales Representative, CEO (view).
- **Module:** `sales`
- **Code:** `backend/app/modules/sales/pipeline.py` (`/api/opportunities`), `frontend/src/pages/sales/Pipeline.jsx`
- **What:** a board of opportunities in five stages: Lead, RFQ received, Quoted, PO received, Lost. Each card shows value by currency. Opportunities created by code go through `pipeline.new_opportunity` (email RFQs, website leads, shortfall actions).
- **Workflow:** add an opportunity (or let an inbound RFQ create one), build a quotation from it, mark the PO received when the customer orders. There is no opportunity detail page; citations link to the customer page or to Intelligence (`/intel/deals?opp={id}`).

## Customers
- **Route:** `/sales/customers`, detail at `/sales/customers/:code`.
- **Roles:** Sales Manager, Sales Representative (create and edit), CEO (view).
- **Module:** `sales`
- **Code:** `backend/app/modules/sales/customers.py` (`/api/customers`), `frontend/src/pages/sales/Customers.jsx`, `CustomerDetail.jsx`
- **What:** customer master with contacts, installed equipment, territory and a **Portal access** tab (`PortalAccessCard.jsx`). Dev DB lists can pass 700 rows, so the picker searches on the server.
- **Workflow:** create customer, add contacts and decision-makers, record installed equipment (serial, model, last service). Import customers, contacts and equipment in bulk from Super Admin > Data import ([system.md](system.md)); import customers before contacts and equipment.
- **Automations:** `existing_data_sync` (02:00) pulls from the current systems when configured.
> Shared code rule: other modules create customers through `sales/customers.insert_customer`, never by importing the router.

## Quotations
- **Route:** `/sales/quotations`, builder at `/sales/quotations/new` and `/sales/quotations/:id/edit`, detail at `/sales/quotations/:id`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `sales`
- **Code:** `backend/app/modules/sales/quotations.py`, `pricing.py`, `frontend/src/pages/sales/QuoteBuilder.jsx`, `QuoteDetail.jsx`
- **What:** price lists (catalog), stock availability and reservation, quoted lead times, send, accept (PO received) and lost.
- **Workflow:** draft with lines from the price list, stock is reserved, request approval if needed, send, then **Accept** to turn the customer PO into a sales order that Logistics works ([logistics.md](logistics.md)), or mark lost.
- **Automations:** `quote_follow_ups` (09:00 daily) emails customers on open quotations at the days set in `quote_follow_up_days` (default 3, 7, 14). `reservation_expiry` (hourly at :05) releases reservations after `reservation_hold_days` (default 14). See [inventory.md](inventory.md).
- **Approvals:** a quotation needs approval when a line is discounted above `quote_discount_free_pct` (default 0) or has no list price (a pricing exception). It goes through the `discount` chain of the authority matrix: up to 5% Sales Manager, above that CEO. A pricing exception is treated as 100%, so it lands on the CEO tier by default (behaviour of `pricing.needs_approval`).
> **Warning** With the placeholder `quote_discount_free_pct = 0`, every discount needs approval. Set the real allowance before go-live.

## Equipment due
- **Route:** `/sales/equipment`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `sales`
- **Code:** `backend/app/modules/sales/customers.py` (`GET /api/equipment/due`), `frontend/src/pages/sales/EquipmentDue.jsx`
- **What:** installed machines due for service or replacement, used by the heat map missed-opportunity flags ([field-sales.md](field-sales.md)).

## Rules that drive this module (all PLACEHOLDER until confirmed)
| Rule | Meaning |
|---|---|
| `lead_time_defaults` | Quoted lead time by item category when stock is short (part 14, consumable 14, kit 30, handler 180 days) |
| `quotation_validity_days` | How long a quotation stays valid (30) |
| `quote_discount_free_pct` | Discount allowed without approval (0) |
| `quote_follow_up_days` | Follow-up days after sending (3, 7, 14) |
| `reservation_hold_days` | Reservation hold (14) |

Edit them in Super Admin > Rules & approvals ([system.md](system.md)).

## Related
- Quotation PO to delivery: [logistics.md](logistics.md). Forecast on open quotes: [intelligence.md](intelligence.md). Commission on worked deals: [kpi-commissions.md](kpi-commissions.md).
- The price list is a placeholder price list until JB Elite sends its own (see `docs/CLIENT-BLOCKERS.md`).
