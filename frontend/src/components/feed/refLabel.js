/** What a feed post's record link says: "Open claim EXP-PH-2026-0126", never the stored type key ("expense_claim"). */
const NOUNS = {
  expense_claim: "claim", expense: "claim", cash_advance: "advance", task: "task", visit: "visit", ticket: "ticket",
  work_order: "work order", service_report: "report", quotation: "quote", opportunity: "deal", customer: "customer",
  sales_order: "order", purchase_order: "PO", purchase_request: "request", shipment: "shipment", invoice: "invoice",
  leave_request: "leave", overtime_request: "overtime", approval: "approval", machine: "machine", contract: "contract",
};

export function refText(r) {
  const noun = NOUNS[r.type] || String(r.type || "").replace(/_/g, " ");
  const label = r.label || "";
  return label.toLowerCase().startsWith(noun.toLowerCase()) ? `Open ${label}` : `Open ${noun} ${label}`.trim();
}
