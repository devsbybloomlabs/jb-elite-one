import { useState } from "react";
import { PO_OPEN, PO_CANCELLABLE, PO_NOT_INVOICEABLE, csv } from "@/lib/statuses";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import LinkedFilter, { useCompanyName } from "@/components/ui/LinkedFilter";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney, localToday } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { toast } from "sonner";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, Status, fromMinor, label, useAction, LoadError } from "@/components/biz";
import { fmtDay } from "../dayText";
import { badPrice, priceMinor } from "./price";

const lateBadge = (d) => (d == null ? "" : d > 0 ? <Badge tone="red">{d} days late</Badge> : <Badge tone="green">on time</Badge>);

const PO_STATUS = [{ value: csv(PO_OPEN), label: "Open" }, { value: "pending_approval", label: "Waiting for approval" },
  { value: "sent,partially_received", label: "With supplier" }, { value: "received", label: "Received" }, { value: "", label: "All" }];

export function Orders() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  // Command Deck links here with ?status=, ?late=1, ?supplier_code= and ?company_id= (P21 D)
  const [sp, setSp] = useSearchParams();
  const [status, setStatus] = useState(sp.has("status") ? sp.get("status") : "draft,pending_approval,approved,sent,partially_received");
  const late = sp.get("late") === "1", supplier = sp.get("supplier_code") || "", company = sp.get("company_id") || "";
  const coName = useCompanyName();
  const { data, loading, error } = useApi("/purchasing/orders", { q: q || undefined, status: status || undefined,
    late: late || undefined, supplier_code: supplier || undefined, company_id: company || undefined });
  return (
    <>
      <PageHeader title="Purchase orders" sub="Approvals follow the authority matrix; each step can be automatic or manual." />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input aria-label="Search POs" placeholder="Search number or supplier" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        <Select aria-label="Status" className="w-52" value={status} onChange={(e) => setStatus(e.target.value)} options={PO_STATUS} />
      </div>
      <LinkedFilter parts={sp.toString() ? [PO_STATUS.find((o) => o.value === status)?.label || status, late && "Past the supplier's committed date",
        supplier && `Supplier ${supplier}`, company && coName(company)] : []}
        count={data?.total} noun="purchase order" onClear={() => { setSp({}, { replace: true }); setStatus(PO_STATUS[0].value); }} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="purchase_orders" onRowClick={(p) => nav(`/purchasing/orders/${p.id}`)}
        columns={[
          { key: "number", label: "No.", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.number}</span> },
          { key: "supplier_name", label: "Supplier" },
          { key: "status", label: "Status", render: (p) => <Status value={p.status} /> },
          { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (p) => fmtMoney(p.total_minor, p.currency) },
          { key: "committed_date", label: "Committed delivery", className: "whitespace-nowrap", render: (r) => fmtDay(r.committed_date) },
          { key: "late", label: "", render: (p) => lateBadge(p.days_late) },
        ]} />
    </>
  );
}

/** OPS-18: a partly received PO says so (with its last receipt date) instead of "-". */
const receivedText = (po) => {
  if (po.received_date) return fmtDay(po.received_date);
  const last = (po.receipts || []).at(-1);
  return last ? `Partly, last on ${fmtDay(last.received_date)}` : "Not yet";
};

export function OrderDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: po, error, reload } = useApi(`/purchasing/orders/${id}`);
  const { data: locs } = useApi("/inventory/locations");
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const [recv, setRecv] = useState({});
  const [inv, setInv] = useState({ invoice_no: "", invoice_date: localToday(), rows: {} });
  const [upd, setUpd] = useState({ committed_date: "", note: "" });
  const [reason, setReason] = useState("");
  const [variance, setVariance] = useState(null);
  if (error) return <LoadError error={error} to="/purchasing/orders" back="Purchase orders" />;
  if (!po) return null;
  const edit = can("purchasing", "edit");
  const post = async (key, path, body, msg) => { const r = await run(key, () => api.post(`/purchasing/${path}`, body), msg); if (r) { setDlg(null); reload(); } return r; };
  const openRecv = () => { setRecv(Object.fromEntries(po.lines.map((l) => [l.sku, { qty: String(l.qty - l.received_qty), location: l.location }]))); setDlg("recv"); };
  const openInv = () => { setInv({ invoice_no: "", invoice_date: localToday(), rows: Object.fromEntries(po.lines.map((l) => [l.sku, { qty: String(l.qty), price: fromMinor(l.unit_price_minor) }])) }); setDlg("inv"); };
  const receive = () => post("recv", `orders/${id}/receipts`, { lines: Object.entries(recv).filter(([, v]) => +v.qty > 0).map(([sku, v]) => ({ sku, qty: +v.qty, location: v.location })) },
    (r) => `Goods received${r.data.allocated_to_orders ? `, ${r.data.allocated_to_orders} reserved for waiting orders` : ""}`);
  const invoice = () => {
    const bad = badPrice(Object.entries(inv.rows).filter(([, v]) => +v.qty > 0).map(([sku, v]) => [sku, v.price]));
    if (bad) { toast.error(bad); return null; }
    return invoiceSend();
  };
  const invoiceSend = () => post("inv", `orders/${id}/invoices`, {
    invoice_no: inv.invoice_no, invoice_date: inv.invoice_date || null, currency: po.currency,
    lines: Object.entries(inv.rows).filter(([, v]) => +v.qty > 0).map(([sku, v]) => ({ sku, qty: +v.qty, unit_price_minor: priceMinor(v.price) })),
  }).then((r) => {
    if (r) (r.data.status === "matched" ? toast.success("Invoice matched PO and receipts") : toast.warning("Invoice flagged: doesn't match the PO or receipts"));
  });
  const open = ["approved", "sent", "partially_received"].includes(po.status); // can receive goods (a subset of PO_OPEN)
  // same rule as the API: no supplier invoice on a draft, pending-approval or cancelled PO
  const canInvoice = !PO_NOT_INVOICEABLE.includes(po.status);
  return (
    <>
      <PageHeader title={<>Purchase order <span className="whitespace-nowrap">{po.number}</span></>} sub={<Link className="hover:underline" to={`/purchasing/suppliers/${po.supplier_code}`}>{po.supplier_name}</Link>}
        actions={edit && <>
          {po.status === "draft" && <Button busy={busy === "sub"} onClick={() => post("sub", `orders/${id}/submit`, {}, "Submitted for approval")}>Submit for approval</Button>}
          {po.status === "approved" && <Button busy={busy === "send"} onClick={() => post("send", `orders/${id}/send`, {}, "PO emailed to supplier")}>Send to supplier</Button>}
          {open && <Button onClick={openRecv}>Receive goods</Button>}
          {canInvoice && <Button variant="ghost" onClick={openInv}>Record supplier invoice</Button>}
          {open && <Button variant="ghost" onClick={() => setDlg("upd")}>Log supplier update</Button>}
          {PO_CANCELLABLE.includes(po.status) && can("purchasing", "approve") && <Button variant="danger" onClick={() => { setReason(""); setDlg("cancel"); }}>Cancel</Button>}
          {po.status === "partially_received" && can("purchasing", "approve") && <Button variant="danger" data-testid="close-short" onClick={() => { setReason(""); setDlg("short"); }}>Close short</Button>}
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-2"><Status value={po.status} />{lateBadge(po.days_late)}
        {po.status === "pending_approval" && po.approval && (
          <span className="text-xs text-white/60">Waiting for {label(po.approval.steps?.[po.approval.current]?.role || "approver")} (step {po.approval.current + 1} of {po.approval.steps?.length || 1}).{" "}
            <Link className="text-jb-soft hover:underline" to={`/approvals/${po.approval.id}`}>Open approval</Link>. Supplier invoices can be recorded once it is approved.</span>)}
      </div>
      {po.rejected_note && po.status === "draft" && <div className="mb-4"><Alert kind="warning">Approval was rejected: {po.rejected_note}</Alert></div>}
      <Card className="mb-4">
        <KeyVals items={[["Total", fmtMoney(po.total_minor, po.currency)], ["Committed delivery", fmtDay(po.committed_date)],
          ["Originally committed", fmtDay(po.original_committed_date)], ["Received", receivedText(po)], ["Created by", po.created_by?.name],
          ["Created", fmtDateTime(po.created_at)]]} />
        {po.approval && <div className="mt-3 flex items-center gap-2 text-sm">Sign-off: <Link className="text-jb-soft hover:underline" to={`/approvals/${po.approval.id}`}><Status value={po.approval.status} /></Link></div>}
        {po.purchase_request_id && <p className="mt-1 text-sm"><Link className="text-jb-soft hover:underline" to={`/purchasing/requests/${po.purchase_request_id}`}>Purchase request {po.purchase_request_number || ""}</Link></p>}
        {po.sales_order_ids?.map((s) => can("logistics") && <p key={s} className="mt-1 text-sm"><Link className="text-jb-soft hover:underline" to={`/logistics/orders/${s}`}>Customer order waiting on this PO</Link></p>)}
      </Card>
      <DataTable rows={po.lines} rowKey="sku" columns={[
        { key: "sku", label: "SKU", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.sku}</span> }, { key: "description", label: "Description" },
        { key: "qty", label: "Ordered", className: "whitespace-nowrap text-right tabular-nums" }, { key: "received_qty", label: "Received", className: "whitespace-nowrap text-right tabular-nums" },
        { key: "price", label: "Unit price", className: "whitespace-nowrap text-right tabular-nums", render: (l) => fmtMoney(l.unit_price_minor, po.currency) },
        { key: "committed_date", label: "Committed", className: "whitespace-nowrap", render: (r) => fmtDay(r.committed_date) }, { key: "revised_date", label: "Supplier's new date", className: "whitespace-nowrap", render: (r) => fmtDay(r.revised_date) }, { key: "actual_date", label: "Actual", className: "whitespace-nowrap", render: (r) => fmtDay(r.actual_date) },
        { key: "late", label: "", render: (l) => lateBadge(l.days_late) },
      ]} />
      {po.invoices.length > 0 && (
        <Card title="Supplier invoices (three-way match)" className="mt-4">
          {po.invoices.map((i) => (
            <div key={i.id} className="border-b border-white/[0.06] py-3 text-sm last:border-0">
              <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{i.invoice_no}</span><Status value={i.status} /><span className="ml-auto">{fmtMoney(i.total_minor, i.currency)}</span></div>
              {i.match.issues.length > 0 && <ul className="mt-2 list-disc pl-5 text-red-300">{i.match.issues.map((x) => <li key={x}>{x}</li>)}</ul>}
              {i.resolution && <p className="mt-1 text-white/50">Accepted: {i.resolution.reason} ({i.resolution.by.name})</p>}
              {i.status === "discrepancy" && can("purchasing", "approve") && (
                <Button variant="ghost" className="mt-2" onClick={() => { setVariance(i); setReason(""); }}>Accept variance</Button>
              )}
            </div>
          ))}
        </Card>
      )}
      {po.supplier_updates.length > 0 && (
        <Card title="Supplier updates" className="mt-4">
          <ul className="space-y-1.5 text-sm text-white/70">
            {po.supplier_updates.map((u, i) => <li key={i}>{fmtDateTime(u.at)}: {u.note}{u.committed_date !== u.old_committed_date && ` (date ${fmtDay(u.old_committed_date)} to ${fmtDay(u.committed_date)})`}</li>)}
          </ul>
        </Card>
      )}
      <FormDialog open={dlg === "recv"} onOpenChange={(o) => setDlg(o ? "recv" : null)} title="Receive goods" submitLabel="Receive" busy={busy === "recv"} onSubmit={receive}
        description="Stock goes up and is reserved for any customer order waiting on it.">
        {po.lines.filter((l) => l.received_qty < l.qty).map((l) => (
          <div key={l.sku} className="grid grid-cols-[90px_1fr] items-end gap-2 sm:grid-cols-[1fr_90px_150px]">
            <p className="col-span-full text-sm sm:col-span-1 sm:pb-2.5"><span className="font-mono text-xs">{l.sku}</span> <span className="text-white/40">{l.received_qty}/{l.qty}</span></p>
            <Input label="Qty" type="number" min="0" value={recv[l.sku]?.qty || ""} onChange={(e) => setRecv({ ...recv, [l.sku]: { ...recv[l.sku], qty: e.target.value } })} />
            <Select label="Location" value={recv[l.sku]?.location || ""} onChange={(e) => setRecv({ ...recv, [l.sku]: { ...recv[l.sku], location: e.target.value } })}
              options={(locs?.items || []).map((x) => x.id)} />
          </div>
        ))}
      </FormDialog>
      <FormDialog open={dlg === "inv"} onOpenChange={(o) => setDlg(o ? "inv" : null)} title="Record supplier invoice" submitLabel="Check and save" busy={busy === "inv"} onSubmit={invoice}
        description="Matched automatically against the PO and goods received.">
        <div className="grid grid-cols-2 gap-3">
          <Input label="Invoice number" required value={inv.invoice_no} onChange={(e) => setInv({ ...inv, invoice_no: e.target.value })} />
          <Input label="Invoice date" type="date" value={inv.invoice_date} onChange={(e) => setInv({ ...inv, invoice_date: e.target.value })} />
        </div>
        {po.lines.map((l) => (
          <div key={l.sku} className="grid grid-cols-[90px_1fr] items-end gap-2 sm:grid-cols-[1fr_90px_130px]">
            <p className="col-span-full font-mono text-xs sm:col-span-1 sm:pb-2.5">{l.sku}</p>
            <Input label="Qty" type="number" min="0" value={inv.rows[l.sku]?.qty || ""} onChange={(e) => setInv({ ...inv, rows: { ...inv.rows, [l.sku]: { ...inv.rows[l.sku], qty: e.target.value } } })} />
            <Input label={`Price (${po.currency})`} inputMode="decimal" value={inv.rows[l.sku]?.price || ""} onChange={(e) => setInv({ ...inv, rows: { ...inv.rows, [l.sku]: { ...inv.rows[l.sku], price: e.target.value } } })} />
          </div>
        ))}
      </FormDialog>
      <FormDialog open={dlg === "upd"} onOpenChange={(o) => setDlg(o ? "upd" : null)} title="Log supplier update" busy={busy === "upd"}
        onSubmit={() => post("upd", `orders/${id}/supplier-update`, { committed_date: upd.committed_date || null, note: upd.note }, "Supplier update logged")}
        description="From the supplier's email. A new date moves the customer's ETA and the next customer update reflects it.">
        <Input label="New committed date (if changed)" type="date" value={upd.committed_date} onChange={(e) => setUpd({ ...upd, committed_date: e.target.value })} />
        <Input label="What the supplier said" required value={upd.note} onChange={(e) => setUpd({ ...upd, note: e.target.value })} />
      </FormDialog>
      <FormDialog open={!!variance} onOpenChange={(o) => !o && setVariance(null)} title="Accept invoice variance" busy={busy === "var"}
        onSubmit={async () => { if (await post("var", `invoices/${variance.id}/accept-variance`, { reason }, "Variance accepted")) setVariance(null); }}>
        <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Freight surcharge agreed by email" />
      </FormDialog>
      <FormDialog open={dlg === "short"} onOpenChange={(o) => setDlg(o ? "short" : null)} title="Close this PO short" submitLabel="Close short" busy={busy === "short"} hold
        description="Use this when the supplier will not send the rest. The PO closes as received with what came in, the missing quantity goes back to its purchase request, and the orders waiting on it are told."
        onSubmit={() => post("short", `orders/${id}/close-short`, { reason }, "PO closed short")}>
        <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Supplier discontinued the item" />
      </FormDialog>
      <FormDialog open={dlg === "cancel"} onOpenChange={(o) => setDlg(o ? "cancel" : null)} title="Cancel PO" submitLabel="Cancel PO" busy={busy === "cancel"} hold
        onSubmit={() => post("cancel", `orders/${id}/cancel`, { approve: false, comment: reason }, "PO cancelled")}>
        <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} />
      </FormDialog>
    </>
  );
}
