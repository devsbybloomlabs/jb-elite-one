import { useState } from "react";
import LostReason from "@/pages/sales/lostReason";
import SaveToSharePoint from "@/components/SaveToSharePoint";
import { Link, useNavigate, useParams } from "react-router-dom";
import { FileDown, Printer } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Textarea } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import NativeSelect from "@/components/ui/NativeSelect";
import { Card, FormDialog, KeyVals, Status, useAction } from "@/components/biz";
import { useQuotePdf } from "./QuotePrint";

const TERM_KEYS = ["terms", "payment_terms", "vat_rate_pct", "vat_inclusive", "validity_days"];
const termsForm = (ov = {}) => Object.fromEntries(TERM_KEYS.map((k) => [k, ov[k] == null ? "" : String(ov[k])]));
const termsBody = (f) => ({
  terms: f.terms.trim() || null, payment_terms: f.payment_terms.trim() || null,
  vat_rate_pct: f.vat_rate_pct === "" ? null : Number(f.vat_rate_pct),
  vat_inclusive: f.vat_inclusive === "" ? null : f.vat_inclusive === "true",
  validity_days: f.validity_days === "" ? null : Number(f.validity_days),
});

export default function QuoteDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: q, error, reload } = useApi(`/quotations/${id}`);
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const [po, setPo] = useState({ customer_po: "", po_date: "" });
  const [reason, setReason] = useState("");
  const [tf, setTf] = useState(termsForm());
  const [pdf, pdfBusy] = useQuotePdf(id);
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
  const saveTerms = async () => {
    if (await run("terms", () => api.put(`/quotations/${id}`, { terms: termsBody(tf) }), "Quotation terms saved")) { setDlg(null); reload(); }
  };
  const doc = q.document;
  const lost = async () => { if (await run("lost", () => api.post(`/quotations/${id}/lost`, { reason }), "Marked lost, stock released")) { setDlg(null); reload(); } };

  return (
    <>
      <PageHeader title={`Quotation ${q.number}`} sub={<Link className="hover:underline" to={`/sales/customers/${q.customer_code}`}>{q.customer_name}</Link>}
        actions={<>
          {edit && editable && <Button variant="ghost" onClick={() => nav(`/sales/quotations/${id}/edit`)}>Edit</Button>}
          {edit && q.status === "draft" && q.needs_approval && <Button busy={busy === "apr"} onClick={() => act("apr", "request-approval", "Sent for approval")}>Request approval</Button>}
          {edit && ((q.status === "draft" && !q.needs_approval) || q.status === "approved") && <Button busy={busy === "send"} onClick={() => act("send", "send", "Quotation sent to the customer")}>Send to customer</Button>}
          {edit && q.status === "sent" && <Button onClick={() => { if (q.portal_po) setPo({ customer_po: q.portal_po.number, po_date: (q.portal_po.at || "").slice(0, 10) }); setDlg("accept"); }}>Record customer PO</Button>}
          {edit && ["draft", "pending_approval", "approved", "sent", "rejected"].includes(q.status) && <Button variant="danger" onClick={() => setDlg("lost")}>Mark lost</Button>}
          {edit && ["lost", "expired"].includes(q.status) && <Button busy={busy === "reopen"} onClick={() => act("reopen", "reopen", "Reopened as a draft: stock is reserved again")} data-testid="quote-reopen">Reopen</Button>}{/* FLOW3-13 */}
          <Button variant="ghost" busy={pdfBusy} onClick={pdf} title="Download the quotation as a PDF for the customer"><FileDown size={14} /> PDF</Button>
          <SaveToSharePoint kind="quotation" id={id} links={q.sharepoint} onSaved={reload} />{/* P26D */}
          <Button variant="ghost" onClick={() => nav(`/sales/quotations/${id}/print`)} title="Open the printable page"><Printer size={14} /> Print</Button>
        </>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Status value={q.status} />
        {q.needs_approval && <Badge tone="amber">{q.approval_reasons.join("; ")}</Badge>}
        {q.placeholder_pricing && <Badge tone="neutral">Sample price list</Badge>}
      </div>
      {q.status === "pending_approval" && <div className="mb-4"><Alert kind="info">Send to customer unlocks once the approval is granted.</Alert></div>}
      {q.status === "rejected" && <div className="mb-4"><Alert kind="warning">Approver rejected this quotation{q.approval_note ? `: ${q.approval_note}` : ""}. Edit it and request approval again.</Alert></div>}
      <Card className="mb-4">
        <KeyVals items={[["Total", fmtMoney(q.total_minor, q.currency)], ["Total with VAT", fmtMoney(doc.totals.total_minor, q.currency)], q.discount_minor > 0 && ["Discount vs list", fmtMoney(q.discount_minor, q.currency)],
          ["Contact", q.contact ? `${q.contact.name} (${q.contact.email})` : null], ["Prepared by", q.created_by?.name],
          ["Lead time", q.lead_time_days ? `${q.lead_time_days} days` : "ex-stock"], ["Valid until", q.valid_until || (["draft", "pending_approval", "approved", "rejected"].includes(q.status) ? "Set when sent" : null)],
          ["Sent", q.sent_at ? fmtDateTime(q.sent_at) : null], ["Customer PO", q.customer_po || (q.portal_po ? `${q.portal_po.number} (sent from the portal ${fmtDateTime(q.portal_po.at)}, not recorded yet)` : null)]]} />
        {q.notes && <p className="mt-4 whitespace-pre-wrap text-sm text-white/70"><span className="text-white/45">Notes for the customer: </span>{q.notes}</p>}
        {q.approval && (
          <p className="mt-4 text-sm text-white/60">Approval: <Link className="text-jb-soft hover:underline" to={`/approvals/${q.approval.id}`}>{q.approval.status}</Link>
            {q.approval.status === "pending" && ` (waiting on ${q.approval.steps[q.approval.current].role.replace(/_/g, " ")})`}</p>
        )}
        {q.sales_order_id && can("logistics") && <p className="mt-2 text-sm"><Link className="text-jb-soft hover:underline" to={`/logistics/orders/${q.sales_order_id}`}>Open the sales order</Link></p>}
      </Card>
      <Card title="Quotation terms" className="mb-4"
        actions={edit && editable && <Button variant="ghost" onClick={() => { setTf(termsForm(q.terms_override)); setDlg("terms"); }}>Edit terms</Button>}>
        <KeyVals items={[["Payment terms", doc.terms.payment_terms],
          ["VAT", doc.terms.vat_note || `${doc.terms.vat_rate_pct}%${doc.terms.vat_inclusive ? ", included in prices" : ", added to prices"}`],
          ["Validity", doc.validity]]} />
        <p className="mt-4 whitespace-pre-wrap text-sm text-white/70">{doc.terms.terms}</p>
        <p className="mt-3 text-xs text-white/45">
          {doc.terms.overridden.length ? "This quotation has its own terms." : "From the Quotation terms rule."}
          {doc.placeholder && " The standard wording is a placeholder until JB Elite confirms it."}
        </p>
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
      <FormDialog open={dlg === "terms"} onOpenChange={(o) => setDlg(o ? "terms" : null)} title="Quotation terms" submitLabel="Save terms" busy={busy === "terms"} onSubmit={saveTerms} wide
        description="Leave a field empty to use the standard wording from the Quotation terms rule. These print on the PDF.">
        <Textarea label="Terms and conditions" rows={5} value={tf.terms} onChange={(e) => setTf({ ...tf, terms: e.target.value })} placeholder={doc.terms.overridden.includes("terms") ? "" : doc.terms.terms} />
        <Input label="Payment terms" value={tf.payment_terms} onChange={(e) => setTf({ ...tf, payment_terms: e.target.value })} placeholder={doc.terms.overridden.includes("payment_terms") ? "" : doc.terms.payment_terms} />
        <div className="grid gap-4 sm:grid-cols-3">
          <Input label="VAT rate %" type="number" min="0" max="50" step="0.01" value={tf.vat_rate_pct} onChange={(e) => setTf({ ...tf, vat_rate_pct: e.target.value })} placeholder="Company rate" />
          <div className="space-y-1.5">
            <label htmlFor="q-vat-incl" className="text-xs font-semibold text-white/60">Prices include VAT</label>
            <NativeSelect id="q-vat-incl" value={tf.vat_inclusive} onChange={(e) => setTf({ ...tf, vat_inclusive: e.target.value })}>
              <option value="">Standard</option><option value="false">No, VAT is added</option><option value="true">Yes, VAT included</option>
            </NativeSelect>
          </div>
          <Input label="Valid for (days)" type="number" min="1" max="365" value={tf.validity_days} onChange={(e) => setTf({ ...tf, validity_days: e.target.value })} placeholder={String(doc.terms.overridden.includes("validity_days") ? "" : doc.terms.validity_days)} />
        </div>
      </FormDialog>
      <FormDialog open={dlg === "lost"} onOpenChange={(o) => setDlg(o ? "lost" : null)} title="Mark quotation lost" submitLabel="Mark lost" busy={busy === "lost"} onSubmit={lost}
        description={q.opportunity_id ? "Reserved stock is released. If no other quotation on this deal is open, the deal moves to Lost too." : "Reserved stock is released."}>
        {dlg === "lost" && <LostReason onChange={setReason} />}{/* FLOW3-1: the shared picker */}
      </FormDialog>
    </>
  );
}
