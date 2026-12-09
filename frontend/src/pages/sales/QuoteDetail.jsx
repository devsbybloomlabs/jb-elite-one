import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, Status, useAction } from "@/components/biz";

export default function QuoteDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: q, error, reload } = useApi(`/quotations/${id}`);
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const [po, setPo] = useState({ customer_po: "", po_date: "" });
  const [reason, setReason] = useState("");
  if (error) return <Alert>{error}</Alert>;
  if (!q) return null;
  const edit = can("sales", "edit");
  const editable = ["draft", "rejected"].includes(q.status);
  const act = async (key, path, msg, body) => { if (await run(key, () => api.post(`/quotations/${id}/${path}`, body), msg)) reload(); };
  const accept = async () => {
    const r = await run("accept", () => api.post(`/quotations/${id}/accept`, { customer_po: po.customer_po, po_date: po.po_date || null }),
      (res) => `Sales order ${res.data.sales_order.number} created`);
    if (r) { setDlg(null); can("logistics") ? nav(`/logistics/orders/${r.data.sales_order.id}`) : reload(); }
  };
  const lost = async () => { if (await run("lost", () => api.post(`/quotations/${id}/lost`, { reason }), "Marked lost, stock released")) { setDlg(null); reload(); } };

  return (
    <>
      <PageHeader title={`Quotation ${q.number}`} sub={<Link className="hover:underline" to={`/sales/customers/${q.customer_code}`}>{q.customer_name}</Link>}
        actions={edit && <>
          {editable && <Button variant="ghost" onClick={() => nav(`/sales/quotations/${id}/edit`)}>Edit</Button>}
          {q.status === "draft" && q.needs_approval && <Button busy={busy === "apr"} onClick={() => act("apr", "request-approval", "Sent for approval")}>Request approval</Button>}
          {((q.status === "draft" && !q.needs_approval) || q.status === "approved") && <Button busy={busy === "send"} onClick={() => act("send", "send", "Quotation sent to the customer")}>Send to customer</Button>}
          {q.status === "sent" && <Button onClick={() => setDlg("accept")}>Record customer PO</Button>}
          {["draft", "pending_approval", "approved", "sent", "rejected"].includes(q.status) && <Button variant="danger" onClick={() => setDlg("lost")}>Mark lost</Button>}
        </>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Status value={q.status} />
        {q.needs_approval && <Badge tone="amber">{q.approval_reasons.join("; ")}</Badge>}
        {q.placeholder_pricing && <Badge tone="neutral">Sample price list</Badge>}
      </div>
      {q.status === "pending_approval" && <div className="mb-4"><Alert kind="info">Send to customer unlocks once the approval is granted.</Alert></div>}
      {q.status === "rejected" && <div className="mb-4"><Alert kind="warning">Approver rejected this quotation{q.approval_note ? `: ${q.approval_note}` : ""}. Edit it and request approval again.</Alert></div>}
      <Card className="mb-4">
        <KeyVals items={[["Total", fmtMoney(q.total_minor, q.currency)], q.discount_minor > 0 && ["Discount vs list", fmtMoney(q.discount_minor, q.currency)],
          ["Contact", q.contact ? `${q.contact.name} (${q.contact.email})` : null], ["Prepared by", q.created_by?.name],
          ["Lead time", q.lead_time_days ? `${q.lead_time_days} days` : "ex-stock"], ["Valid until", q.valid_until || (["draft", "pending_approval", "approved", "rejected"].includes(q.status) ? "Set when sent" : null)],
          ["Sent", q.sent_at ? fmtDateTime(q.sent_at) : null], ["Customer PO", q.customer_po]]} />
        {q.notes && <p className="mt-4 whitespace-pre-wrap text-sm text-white/70"><span className="text-white/45">Notes for the customer: </span>{q.notes}</p>}
        {q.approval && (
          <p className="mt-4 text-sm text-white/60">Approval: <Link className="text-jb-soft hover:underline" to={`/approvals/${q.approval.id}`}>{q.approval.status}</Link>
            {q.approval.status === "pending" && ` (waiting on ${q.approval.steps[q.approval.current].role.replace(/_/g, " ")})`}</p>
        )}
        {q.sales_order_id && can("logistics") && <p className="mt-2 text-sm"><Link className="text-jb-soft hover:underline" to={`/logistics/orders/${q.sales_order_id}`}>Open the sales order</Link></p>}
      </Card>
      <DataTable rows={q.lines} rowKey="sku" columns={[
        { key: "sku", label: "SKU", className: "whitespace-nowrap font-mono text-xs" },
        { key: "description", label: "Description" },
        { key: "qty", label: "Qty", className: "text-right tabular-nums" },
        { key: "list", label: "List", className: "whitespace-nowrap text-right tabular-nums", render: (l) => (l.list_price_minor != null ? fmtMoney(l.list_price_minor, q.currency) : <Badge tone="amber">none</Badge>) },
        { key: "unit", label: "Price", className: "whitespace-nowrap text-right tabular-nums", render: (l) => fmtMoney(l.unit_price_minor, q.currency) },
        { key: "disc", label: "Disc.", className: "whitespace-nowrap text-right tabular-nums", render: (l) => (l.discount_pct ? `${l.discount_pct}%` : "") },
        { key: "total", label: "Line total", className: "whitespace-nowrap text-right tabular-nums", render: (l) => fmtMoney(l.line_total_minor, q.currency) },
        { key: "stock", label: "Stock", render: (l) => (["lost", "expired"].includes(q.status) ? <Badge>released</Badge> : l.shortfall ? <Badge tone="amber">{l.reserved_qty} reserved, {l.shortfall} short</Badge> : <Badge tone="green">{l.reserved_qty} reserved</Badge>) },
        { key: "eta", label: "Lead time", render: (l) => (l.lead_time_days ? `${l.lead_time_days} days (${l.eta})` : "ex-stock") },
      ]} />
      {q.follow_ups?.length > 0 && (
        <Card title="Follow-ups" className="mt-4">
          <ul className="space-y-1 text-sm text-white/70">
            {q.follow_ups.filter((f) => f.outcome !== "skipped").map((f, i) => <li key={i}>Day {f.day}: {f.outcome === "auto" ? `reminder sent to ${f.to}` : "queued for review"} · {fmtDateTime(f.at)}</li>)}
          </ul>
        </Card>
      )}
      <FormDialog open={dlg === "accept"} onOpenChange={(o) => setDlg(o ? "accept" : null)} title="Record the customer's PO" submitLabel="Create sales order"
        description="Reserved stock moves to the order. Anything short raises a purchase request automatically." busy={busy === "accept"} onSubmit={accept}>
        <Input label="Customer PO number" required value={po.customer_po} onChange={(e) => setPo({ ...po, customer_po: e.target.value })} />
        <Input label="PO date" type="date" value={po.po_date} onChange={(e) => setPo({ ...po, po_date: e.target.value })} />
      </FormDialog>
      <FormDialog open={dlg === "lost"} onOpenChange={(o) => setDlg(o ? "lost" : null)} title="Mark quotation lost" submitLabel="Mark lost" busy={busy === "lost"} onSubmit={lost}
        description={q.opportunity_id ? "Reserved stock is released. If no other quotation on this deal is open, the deal moves to Lost too." : "Reserved stock is released."}>
        <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Lost on price to competitor" />
      </FormDialog>
    </>
  );
}
