import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import { Card, FormDialog, KeyVals, SkuPicker, Status, useAction, LoadError } from "@/components/biz";
import { fmtDay } from "../dayText";
import { badPrice, priceMinor } from "./price";

// OPS-23: where a request came from, in words
const SOURCES = { manual: "Raised by hand", reorder: "Reorder alert", sales_order: "Sales order short of stock", email: "Email" };
const sourceText = (v) => SOURCES[v] || (v ? v.charAt(0).toUpperCase() + v.slice(1).replace(/_/g, " ") : "");

function NewRequest({ open, onOpenChange, onDone }) {
  const { user } = useAuth();
  const own = (user?.company_ids || []).filter((c) => c !== "*");
  const [company, setCompany] = useState(own[0] || "JBE-PH");
  const [lines, setLines] = useState([{ sku: "", qty: 1 }]);
  const [neededBy, setNeededBy] = useState("");
  const [note, setNote] = useState("");
  const [run, busy] = useAction();
  const submit = async () => {
    if (!lines.some((l) => l.sku)) { toast.error("Pick at least one part to request."); return; }
    if (lines.some((l) => l.sku && !(Number(l.qty) > 0))) { toast.error("Each part needs a quantity of 1 or more."); return; }
    const r = await run("s", () => api.post("/purchasing/requests", { company_id: company, lines: lines.filter((l) => l.sku), needed_by: neededBy || null, note: note || null }), "Request raised");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New purchase request" busy={busy === "s"} onSubmit={submit} wide>
      <div className="grid grid-cols-2 gap-3">
        <Select label="Company" value={company} onChange={(e) => setCompany(e.target.value)} options={own.length ? own : ["JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"]} />
        <Input label="Needed by" type="date" value={neededBy} onChange={(e) => setNeededBy(e.target.value)} />
      </div>
      {lines.map((l, i) => (
        <div key={i} className="flex items-end gap-2">
          <div className="flex-1"><SkuPicker path="/inventory/parts" value={l.sku} companyId={company} label={`Part ${i + 1}`} onChange={(it) => setLines(lines.map((x, j) => (j === i ? { ...x, sku: it.sku } : x)))} /></div>
          <Input aria-label="Quantity" className="w-24" type="number" min="1" value={l.qty} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, qty: +e.target.value } : x)))} />
          <Button type="button" variant="ghost" aria-label="Remove" onClick={() => setLines(lines.filter((_, j) => j !== i))}><Trash2 size={14} /></Button>
        </div>
      ))}
      <Button type="button" variant="ghost" onClick={() => setLines([...lines, { sku: "", qty: 1 }])}><Plus size={14} /> Add item</Button>
      <Input label="Note" value={note} onChange={(e) => setNote(e.target.value)} />
    </FormDialog>
  );
}

export function Requests() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [status, setStatus] = useState("submitted,approved,rfq");
  const { data, loading, error, reload } = useApi("/purchasing/requests", { status: status || undefined });
  const [open, setOpen] = useState(false);
  return (
    <>
      <PageHeader title="Purchase requests" sub="Raised by people, by sales orders that are short, and by low-stock alerts."
        actions={can("purchasing", "create") && <Button onClick={() => setOpen(true)}><Plus size={15} /> New request</Button>} />
      <Select aria-label="Status" className="mb-4 w-56" value={status} onChange={(e) => setStatus(e.target.value)}
        options={[{ value: "submitted,approved,rfq", label: "Open" }, { value: "submitted", label: "Waiting for approval" }, { value: "ordered", label: "Ordered" }, { value: "", label: "All" }]} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="purchase_requests" empty={status ? "No requests in this view. Choose All in the filter, or tap New request." : "No purchase requests yet."} onRowClick={(r) => nav(`/purchasing/requests/${r.id}`)}
        columns={[
          { key: "number", label: "No.", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.number}</span> },
          { key: "status", label: "Status", className: "whitespace-nowrap", render: (r) => <Status value={r.status} /> },
          { key: "source", label: "Source", className: "whitespace-nowrap", render: (r) => sourceText(r.source) },
          { key: "items", label: "Items", className: "min-w-[11rem]", render: (r) => r.lines.map((l, i) => <span key={l.sku + i}>{i > 0 && ", "}<span className="whitespace-nowrap">{l.qty} x {l.sku}</span></span>) },
          { key: "needed_by", label: "Needed by", className: "whitespace-nowrap", render: (r) => fmtDay(r.needed_by) },
          { key: "created_at", label: "Raised", className: "whitespace-nowrap", render: (r) => fmtDateTime(r.created_at) },
        ]} />
      <NewRequest open={open} onOpenChange={setOpen} onDone={(r) => { reload(); nav(`/purchasing/requests/${r.id}`); }} />
    </>
  );
}

export function RequestDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: pr, error, reload } = useApi(`/purchasing/requests/${id}`);
  const { data: sups } = useApi("/purchasing/suppliers");
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const [picked, setPicked] = useState([]);
  const [po, setPo] = useState({ supplier_code: "", currency: "USD", prices: {} });
  const [comment, setComment] = useState("");
  if (error) return <LoadError error={error} to="/purchasing" back="Purchase requests" />;
  if (!pr) return null;
  const decide = async (approve) => { if (await run(approve ? "a" : "r", () => api.post(`/purchasing/requests/${id}/decide`, { approve, comment: comment || null }), approve ? "Approved" : "Rejected")) reload(); };
  const rfq = async () => {
    const r = await run("rfq", () => api.post("/purchasing/rfqs", { purchase_request_id: id, supplier_codes: picked }), "RFQ emailed to suppliers");
    if (r) nav(`/purchasing/rfqs/${r.data.id}`);
  };
  const direct = async () => {
    const bad = badPrice(pr.lines.map((l) => [l.sku, po.prices[l.sku]]));
    if (bad) { toast.error(bad); return; }
    const r = await run("po", () => api.post("/purchasing/orders", {
      supplier_code: po.supplier_code, company_id: pr.company_id, currency: po.currency, purchase_request_id: id,
      lines: pr.lines.map((l) => ({ sku: l.sku, qty: l.qty, description: l.description, unit_price_minor: priceMinor(po.prices[l.sku] || 0) ?? 0 })),
    }), "Draft PO created");
    if (r) nav(`/purchasing/orders/${r.data.id}`);
  };
  return (
    <>
      <PageHeader title={<>Purchase request <span className="whitespace-nowrap">{pr.number}</span></>} sub={pr.note}
        actions={<>
          {pr.status === "submitted" && can("purchasing", "approve") && <>
            <Button info="Approve" busy={busy === "a"} onClick={() => decide(true)}>Approve</Button>
            <Button info="Reject" variant="danger" busy={busy === "r"} onClick={() => decide(false)}>Reject</Button>
          </>}
          {pr.status === "approved" && can("purchasing", "create") && <>
            <Button onClick={() => setDlg("rfq")}>Request supplier quotes</Button>
            <Button variant="ghost" onClick={() => setDlg("po")}>Order directly</Button>
          </>}
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {pr.status === "ordered" && pr.purchase_orders.length > 0 && pr.purchase_orders.every((p) => ["draft", "pending_approval"].includes(p.status))
          ? <Badge tone="amber">{pr.purchase_orders.some((p) => p.status === "pending_approval") ? "PO waiting for approval" : "PO in draft"}</Badge> : <Status value={pr.status} />}
      </div>
      {pr.status === "submitted" && can("purchasing", "approve") && <Input className="mb-4 max-w-md" label="Comment (required to reject)" value={comment} onChange={(e) => setComment(e.target.value)} />}
      <Card className="mb-4">
        <KeyVals items={[["Company", pr.company_id], ["Source", sourceText(pr.source)],
          pr.approval && ["Sign-off", <Link key="so" className="text-jb-soft hover:underline" to={`/approvals/${pr.approval.id}`}><Status value={pr.approval.status} /></Link>], ["Needed by", fmtDay(pr.needed_by)], ["Raised by", pr.requested_by?.name],
          ["Raised", fmtDateTime(pr.created_at)], pr.sales_order && ["For order", can("logistics") && pr.sales_order.id ? <Link className="text-jb-soft hover:underline" to={`/logistics/orders/${pr.sales_order.id}`}>{pr.sales_order.number} · {pr.sales_order.customer_name}</Link> : `${pr.sales_order.number} · ${pr.sales_order.customer_name}`]]} />
        {pr.rfq && <p className="mt-3 text-sm"><Link className="text-jb-soft hover:underline" to={`/purchasing/rfqs/${pr.rfq.id}`}>RFQ {pr.rfq.number}</Link></p>}
        {pr.purchase_orders.map((p) => <p key={p.id} className="mt-1 text-sm"><Link className="text-jb-soft hover:underline" to={`/purchasing/orders/${p.id}`}>{p.number} · {p.supplier_name}</Link></p>)}
      </Card>
      <DataTable rows={pr.lines} rowKey="sku" columns={[
        { key: "sku", label: "SKU", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.sku}</span> }, { key: "description", label: "Description" },
        { key: "qty", label: "Qty", className: "whitespace-nowrap text-right tabular-nums" },
        ...(pr.lines.some((l) => l.location) ? [{ key: "location", label: "For location" }] : []),
      ]} />
      <FormDialog open={dlg === "rfq"} onOpenChange={(o) => setDlg(o ? "rfq" : null)} title="Request supplier quotes" submitLabel="Email RFQ" busy={busy === "rfq"} onSubmit={rfq}
        description="Each supplier gets the item list by email. Enter their replies to compare side by side.">
        <ul className="space-y-2">
          {(sups?.items || []).map((s) => (
            <li key={s.code}>
              <label className="flex items-center gap-3 text-sm">
                <Checkbox checked={picked.includes(s.code)} onCheckedChange={(v) => setPicked(v ? [...picked, s.code] : picked.filter((c) => c !== s.code))} />
                <span className="flex-1">{s.name} <span className="text-white/40">{s.country} · {s.lead_time_days} days</span></span>
              </label>
            </li>
          ))}
        </ul>
      </FormDialog>
      <FormDialog open={dlg === "po"} onOpenChange={(o) => setDlg(o ? "po" : null)} title="Order directly" submitLabel="Create draft PO" busy={busy === "po"} onSubmit={direct}
        description="For small orders. Above the configured amount a supplier RFQ is required.">
        <div className="grid grid-cols-2 gap-3">
          <Select label="Supplier" value={po.supplier_code} onChange={(e) => setPo({ ...po, supplier_code: e.target.value })} placeholder="Choose"
            options={(sups?.items || []).map((s) => ({ value: s.code, label: s.name }))} />
          <Select label="Currency" value={po.currency} onChange={(e) => setPo({ ...po, currency: e.target.value })} options={["USD", "PHP", "THB", "SGD"]} />
        </div>
        {pr.lines.map((l) => (
          <Input key={l.sku} label={`${l.qty} x ${l.sku}: unit price`} inputMode="decimal" required value={po.prices[l.sku] || ""}
            onChange={(e) => setPo({ ...po, prices: { ...po.prices, [l.sku]: e.target.value } })} />
        ))}
      </FormDialog>
    </>
  );
}
