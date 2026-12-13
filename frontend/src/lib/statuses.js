/**
 * The one frontend definition of "open" and "done" for purchase orders and sales orders (P28 FLOW4-R2). It mirrors the
 * backend's `purchasing/service.PO_OPEN` and `logistics/orders.OPEN_SO` / `DONE_SO`; change both together. Pages
 * (purchase orders, logistics orders) read these and never copy a status list.
 */
export const PO_OPEN = ["draft", "pending_approval", "approved", "sent", "partially_received"];
/** A PO that can still be cancelled by a person with approve rights (not yet received). */
export const PO_CANCELLABLE = ["draft", "pending_approval", "approved", "sent"];
/** A PO with no invoice allowed yet: drafts, waiting for approval, cancelled. */
export const PO_NOT_INVOICEABLE = ["draft", "pending_approval", "cancelled"];
/** A PO that no longer waits on the supplier. */
export const PO_DONE = ["received", "closed", "cancelled"];

export const SO_OPEN = ["awaiting_stock", "ready", "partially_shipped", "shipped"];
export const SO_DONE = ["delivered", "closed", "cancelled"];

export const csv = (list) => list.join(",");
export const isPoDone = (s) => PO_DONE.includes(s);
export const isSoDone = (s) => SO_DONE.includes(s);
