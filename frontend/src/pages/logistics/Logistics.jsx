import { useState } from "react";
import { SO_OPEN, csv, isPoDone, isSoDone } from "@/lib/statuses";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import { Link, Navigate, Route, Routes, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CheckCircle2, Circle } from "lucide-react";
import { api } from "@/lib/api";
import { companyToday, fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FileInput, FileLink, FormDialog, KeyVals, SectionTabs, Status, label, statusLabel, useAction, LoadError } from "@/components/biz";
import Tracking from "./Tracking";
import LinkedFilter, { useCompanyName } from "@/components/ui/LinkedFilter";
import { daysInText, fmtDay } from "../dayText";

const SHIP_STATUSES = ["booked", "in_transit", "at_port", "customs", "out_for_delivery", "exception"];
const STATUS_NAMES = { booked: "Booked", in_transit: "In transit", at_port: "At port", customs: "In customs", out_for_delivery: "Out for delivery", exception: "Exception" };
const CARRIERS = ["DHL", "FedEx", "UPS", "LBC", "J&T Express", "2GO", "Maersk", "Cebu Pacific Cargo"];

function dateBadge(o) {
  if (o.status === "delivered") return o.delivered_date > o.committed_date ? <Badge tone="amber">delivered late</Badge> : <Badge tone="green">on time</Badge>;
  if (o.delayed) return o.committed_date >= companyToday() ? <Badge tone="amber">ETA after commitment</Badge> : <Badge tone="red">past due</Badge>;
  if (o.at_risk) return <Badge tone="amber">at risk</Badge>;
  return "";
}

const ORDER_STATUS = [{ value: csv(SO_OPEN), label: "Open" }, { value: "awaiting_stock", label: "Waiting for stock" },
  { value: "ready", label: "Ready to ship" }, { value: "shipped,partially_shipped", label: "In transit" }, { value: "delivered", label: "Delivered" }, { value: "", label: "All" }];

function Orders() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  // Command Deck links here with the filters its figure counts (SVC-02, P21 D): status, from (created since), late,
  // booked with po_from/po_to (customer POs dated in a period, cancelled left out) and company_id
  const [sp, setSp] = useSearchParams();
  const booked = sp.get("booked") === "1";
  const [status, setStatus] = useState(sp.has("status") ? sp.get("status") : booked ? "" : "awaiting_stock,ready,partially_shipped,shipped");
  const from = sp.get("from") || "";
  const late = sp.get("late") === "1";
  const poFrom = sp.get("po_from") || "", poTo = sp.get("po_to") || "", company = sp.get("company_id") || "";
  const coName = useCompanyName();
  const { data, loading, error } = useApi("/logistics/orders", { q: q || undefined, status: status || undefined, created_from: from || undefined,
    late: late || undefined, booked: booked || undefined, po_from: poFrom || undefined, po_to: poTo || undefined, company_id: company || undefined });
  const linked = sp.toString() ? [ORDER_STATUS.find((o) => o.value === status)?.label || status, late && "Past the committed date",
    booked && "Not cancelled", (poFrom || poTo) && `Customer PO dated ${fmtDay(poFrom)} to ${fmtDay(poTo)}`,
    from && `Created since ${fmtDay(from)}`, company && coName(company)] : [];
  return (
    <>
      <PageHeader title="Customer orders" sub="Every order tracked from customer PO to delivery and payment." />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input aria-label="Search orders" placeholder="Search order, customer or PO" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        <Select aria-label="Status" className="w-52" value={status} onChange={(e) => setStatus(e.target.value)} options={ORDER_STATUS} />
      </div>
      <LinkedFilter parts={linked} count={data?.total} noun="order" onClear={() => { setSp({}, { replace: true }); setStatus(ORDER_STATUS[0].value); }} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="sales_orders" onRowClick={(o) => nav(`/logistics/orders/${o.id}`)}
        columns={[
          { key: "number", label: "Order", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.number}</span> },
          { key: "customer_name", label: "Customer", className: "min-w-[9rem]" },
          { key: "customer_po", label: "Customer PO", className: "whitespace-nowrap" },
          { key: "status", label: "Status", className: "whitespace-nowrap", render: (o) => <Status value={o.status} /> },
          { key: "committed_date", label: "Committed", className: "whitespace-nowrap", render: (r) => fmtDay(r.committed_date) },
          { key: "flag", label: "", render: dateBadge },
          { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (o) => fmtMoney(o.total_minor, o.currency) },
        ]} />
    </>
  );
}

function ShipDialog({ order, onOpenChange, onDone }) {
  const [f, setF] = useState({ carrier: "", mode: "courier", tracking_no: "" });
  const ready = order.lines.filter((l) => l.reserved_qty > 0);
  const [qty, setQty] = useState(Object.fromEntries(ready.map((l) => [l.sku, String(l.reserved_qty)])));
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const lines = Object.entries(qty).filter(([, v]) => +v > 0).map(([sku, v]) => ({ sku, qty: +v }));
    if (await run("s", () => api.post(`/logistics/orders/${order.id}/shipments`, { ...f, lines }), "Dispatched; customer notified")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Dispatch shipment" description="Choose what goes on this shipment. Stock leaves the warehouse now and the customer is notified." busy={busy === "s"} onSubmit={submit} submitLabel="Dispatch">
      {ready.map((l) => (
        <div key={l.sku} className="grid grid-cols-[1fr_100px] items-end gap-2">
          <p className="pb-2.5 text-sm"><span className="font-mono text-xs">{l.sku}</span> <span className="text-white/40">{l.reserved_qty} reserved</span></p>
          <Input label="Ship qty" type="number" min="0" max={l.reserved_qty} value={qty[l.sku]} onChange={(e) => setQty({ ...qty, [l.sku]: e.target.value })} />
        </div>
      ))}
      <div className="grid grid-cols-2 gap-3">
        <Input label="Carrier / shipping line" required list="carrier-list" value={f.carrier} onChange={set("carrier")} />
        <datalist id="carrier-list">{CARRIERS.map((c) => <option key={c} value={c} />)}</datalist>
        <Select label="Mode" value={f.mode} onChange={set("mode")} options={["courier", "truck", "air", "sea"]} />
      </div>
      <Input label="Tracking / B/L number" value={f.tracking_no} onChange={set("tracking_no")} />
    </FormDialog>
  );
}

function StatusDialog({ ship, onOpenChange, onDone }) {
  const [f, setF] = useState({ status: "in_transit", note: "", location: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => { if (await run("s", () => api.post(`/logistics/shipments/${ship.id}/status`, f), "Status updated; customer notified")) { onOpenChange(false); onDone(); } };
  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Shipping status: ${ship.number}`} description="As reported by the shipping line or courier." busy={busy === "s"} onSubmit={submit}>
      <Select label="Status" value={f.status} onChange={set("status")} options={SHIP_STATUSES.map((s) => ({ value: s, label: STATUS_NAMES[s] || statusLabel(s) }))} />
      <p className="text-xs text-white/50">To mark a shipment delivered, upload its proof of delivery.</p>
      <Input label="Where" value={f.location} onChange={set("location")} />
      <Input label="Note" value={f.note} onChange={set("note")} />
    </FormDialog>
  );
}

function CancelShipmentDialog({ ship, onOpenChange, onDone }) {
  const [reason, setReason] = useState("");
  const [run, busy] = useAction();
  const submit = async () => { if (await run("c", () => api.post(`/logistics/shipments/${ship.id}/cancel`, { reason }), "Shipment cancelled; stock is back on the order")) { onOpenChange(false); onDone(); } };
  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Cancel shipment ${ship.number}`} submitLabel="Cancel shipment" busy={busy === "c"} hold
      description="Use this for a dispatch made in error, before its proof of delivery. The units go back on the shelf and are reserved for this order again." onSubmit={submit}>
      <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Wrong quantity packed" />
    </FormDialog>
  );
}

function CommitDialog({ order, onOpenChange, onDone }) {
  const [f, setF] = useState({ committed_date: order.committed_date || "", reason: "" });
  const [run, busy] = useAction();
  const submit = async () => {
    if (await run("c", () => api.post(`/logistics/orders/${order.id}/commit-date`, f), "Committed date changed")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Change committed delivery date"
      description={`Currently ${fmtDay(order.committed_date)}${order.original_committed_date && order.original_committed_date !== order.committed_date ? `, originally ${fmtDay(order.original_committed_date)}` : ""}. The change and the reason are kept on the order timeline.`}
      busy={busy === "c"} onSubmit={submit} submitDisabled={f.reason.trim().length < 3 || !f.committed_date}>
      <Input label="New committed date" type="date" required value={f.committed_date} onChange={(e) => setF({ ...f, committed_date: e.target.value })} />
      <Input label="Reason" required hint="At least 3 characters" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
    </FormDialog>
  );
}

function UploadDialog({ title, description, path, fields, onOpenChange, onDone, success }) {
  const [file, setFile] = useState(null);
  const [vals, setVals] = useState(Object.fromEntries(fields.map((f) => [f.name, f.value || ""])));
  const [run, busy] = useAction();
  const submit = async () => {
    const fd = new FormData();
    fd.append("file", file);
    Object.entries(vals).forEach(([k, v]) => v !== "" && fd.append(k, v));
    if (await run("s", () => api.post(path, fd), success)) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title={title} description={description} busy={busy === "s"} onSubmit={submit}>
      {fields.map((f) => (f.options
        ? <Select key={f.name} label={f.label} value={vals[f.name]} onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })} options={f.options} />
        : <Input key={f.name} label={f.label} type={f.type || "text"} required={f.required} inputMode={f.inputMode} value={vals[f.name]} onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })} />))}
      <FileInput label="File (PDF or photo)" required onChange={setFile} />
    </FormDialog>
  );
}

const PAY_METHODS = [
  { value: "bank_transfer", label: "Bank transfer" }, { value: "usd_wire", label: "USD wire" },
  { value: "check", label: "Check" }, { value: "cash", label: "Cash" }, { value: "card", label: "Card" },
];
const REF_LABEL = { check: "Check number", cash: "Official receipt number", card: "Card approval code" };

/** Customer payment: the wording follows the chosen currency and method (a USD wire is only offered in USD). */
function PaymentDialog({ order, onOpenChange, onDone }) {
  const cur0 = order.currency || "USD";
  const [f, setF] = useState({ amount: "", currency: cur0, method: cur0 === "USD" ? "usd_wire" : "bank_transfer", invoice_no: "", bank_reference: "", received_date: "" });
  const [file, setFile] = useState(null);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const setCurrency = (e) => {
    const currency = e.target.value;
    const method = currency !== "USD" && f.method === "usd_wire" ? "bank_transfer" : currency === "USD" && f.method === "bank_transfer" ? "usd_wire" : f.method;
    setF({ ...f, currency, method });
  };
  const methods = PAY_METHODS.filter((m) => m.value !== "usd_wire" || f.currency === "USD");
  const methodName = PAY_METHODS.find((m) => m.value === f.method)?.label || "Payment";
  const submit = async () => {
    const fd = new FormData();
    fd.append("file", file);
    Object.entries(f).forEach(([k, v]) => v !== "" && fd.append(k, v));
    if (await run("s", () => api.post(`/logistics/orders/${order.id}/payments`, fd), "Payment recorded")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Record payment" busy={busy === "s"} onSubmit={submit}
      description={`${f.method === "usd_wire" ? "USD wire transfer" : `${methodName} in ${f.currency}`}, with the invoice number and proof of payment attached.`}>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Amount" required inputMode="decimal" value={f.amount} onChange={set("amount")} />
        <Select label="Currency" value={f.currency} onChange={setCurrency} options={["USD", "PHP", "THB", "SGD"]} />
        <Select label="Method" value={f.method} onChange={set("method")} options={methods} />
        <Input label="Received on" type="date" value={f.received_date} onChange={set("received_date")} />
      </div>
      <Input label="Invoice number" required value={f.invoice_no} onChange={set("invoice_no")} />
      <Input label={REF_LABEL[f.method] || "Bank reference"} required value={f.bank_reference} onChange={set("bank_reference")} />
      <FileInput label={f.method === "check" ? "Proof of payment (check image or deposit slip)" : f.method === "cash" ? "Proof of payment (receipt)" : "Proof of payment (transfer slip, PDF or photo)"} required onChange={setFile} />
    </FormDialog>
  );
}

function OrderDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: o, error, reload } = useApi(`/logistics/orders/${id}`);
  const [dlg, setDlg] = useState(null);
  const [run, busy] = useAction();
  if (error) return <LoadError error={error} to="/logistics" back="Orders" />;
  if (!o) return null;
  const edit = can("logistics", "edit");
  const payer = edit || can("finance", "edit");
  const waiting = o.lines.some((l) => l.shortfall > 0);
  const partial = waiting && o.lines.some((l) => l.reserved_qty > 0);
  const openPo = o.purchase_orders.find((p) => !isPoDone(p.status));
  const done = isSoDone(o.status);
  const canShip = edit && o.lines.some((l) => l.reserved_qty > 0) && !done;
  // P25 (FLOW2-2): an order can be cancelled until something ships or is paid
  const canCancel = can("logistics", "approve") && !done && !(o.shipments || []).some((s) => s.status !== "cancelled") && !(o.payments || []).length;
  return (
    <>
      <PageHeader title={<>Order <span className="whitespace-nowrap">{o.number}</span></>} sub={<><Link className="hover:underline" to={`/sales/customers/${o.customer_code}`}>{o.customer_name}</Link> · PO {o.customer_po}</>}
        actions={<>
          {canShip && <Button info="Dispatch" variant={waiting ? "ghost" : undefined} onClick={() => setDlg({ kind: "ship" })}>{partial ? "Dispatch partial" : "Dispatch"}</Button>}
          {edit && !done && <Button variant="ghost" busy={busy === "upd"} onClick={async () => {
            const r = await run("upd", () => api.post(`/logistics/orders/${id}/customer-update`), (res) => (res.data.held ? "Update sent (status held: no new supplier news)" : "Customer update sent"));
            if (r) reload();
          }}>Send customer update</Button>}
          {payer && !["closed", "cancelled"].includes(o.status) && <Button variant="ghost" onClick={() => setDlg({ kind: "pay" })}>Record payment</Button>}  {/* a delivered order still takes payments: the last one closes it (FLOW4-17) */}
          {canCancel && <Button variant="danger" onClick={() => setDlg({ kind: "cancel", reason: "" })}>Cancel order</Button>}
        </>} />
      {dlg?.kind === "cancel" && (
        <FormDialog open onOpenChange={() => setDlg(null)} title={`Cancel order ${o.number}?`} submitLabel="Cancel order" hold busy={busy === "cancel"}
          description="Its reserved stock goes back, open purchase requests for it are cancelled and the sales rep is told. This can't be undone."
          onSubmit={async () => { if (await run("cancel", () => api.post(`/logistics/orders/${id}/cancel`, { reason: dlg.reason }), "Order cancelled")) { setDlg(null); reload(); } }}>
          <Input label="Reason" required value={dlg.reason} onChange={(e) => setDlg({ ...dlg, reason: e.target.value })} placeholder="e.g. Customer cancelled their PO" />
        </FormDialog>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-2"><Status value={o.status} />{dateBadge(o)}
        {waiting && openPo && can("purchasing") && <span className="text-xs text-white/55">Waiting on <Link className="text-jb-soft hover:underline" to={`/purchasing/orders/${openPo.id}`}>{openPo.number}</Link> ({statusLabel(openPo.status)})</span>}</div>
      <Card className="mb-4">
        <ol className="flex flex-wrap gap-x-6 gap-y-3" aria-label="Milestones">
          {o.milestones.map((m) => (
            <li key={m.key} className="flex items-center gap-2 text-sm">
              {m.done ? <CheckCircle2 size={18} className="text-emerald-400" aria-hidden /> : <Circle size={18} className="text-white/25" aria-hidden />}
              <span className={m.done ? "text-white" : "text-white/45"}>{m.key === "stock" && !m.done && partial ? "Stock partly reserved" : m.label}</span>
              {m.date && <span className="text-xs text-white/40">{fmtDay(m.date)}</span>}
              <span className="sr-only">{m.done ? "done" : "not yet"}</span>
            </li>
          ))}
        </ol>
      </Card>
      <Card className="mb-4">
        <KeyVals items={[["Committed delivery", <span className="inline-flex flex-wrap items-center gap-2">{fmtDay(o.committed_date)}{edit && !done && <button type="button" className="text-xs text-jb-soft hover:underline" onClick={() => setDlg({ kind: "commit" })}>Change date</button>}</span>], ["Originally committed", fmtDay(o.original_committed_date)],
          ["Supplier ETA", o.predicted_date ? `${fmtDay(o.predicted_date)}${o.eta_buffer?.days ? ` (incl. ${o.eta_buffer.days}-day supplier delay buffer)` : ""}` : null], ["Delivered", fmtDay(o.delivered_date)], ["Total", fmtMoney(o.total_minor, o.currency)],
          ["Paid", fmtMoney(o.paid_minor, o.currency)], ["Quotation", o.quotation_id ? <Link className="text-jb-soft hover:underline" to={`/sales/quotations/${o.quotation_id}`}>{o.quotation_number}</Link> : o.quotation_number], ["Last customer update", o.last_customer_update_at ? fmtDateTime(o.last_customer_update_at) : "never"]]} />
      </Card>
      <DataTable rows={o.lines} rowKey="sku" columns={[
        { key: "sku", label: "SKU", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.sku}</span> }, { key: "description", label: "Description" },
        { key: "qty", label: "Ordered", className: "whitespace-nowrap text-right tabular-nums" }, { key: "reserved_qty", label: "Reserved", className: "whitespace-nowrap text-right tabular-nums" },
        { key: "shipped_qty", label: "Shipped", className: "whitespace-nowrap text-right tabular-nums" },
        { key: "shortfall", label: "", render: (l) => (l.shortfall ? <Badge tone="amber">{l.shortfall} waiting for stock</Badge> : "") },
      ]} />
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Shipments">
          {o.shipments.length === 0 && <p className="text-sm text-white/40">Not shipped yet.</p>}
          {o.shipments.map((s) => (
            <div key={s.id} className="border-b border-white/[0.06] py-3 text-sm last:border-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{s.number}</span><Status value={s.status} />
                <span className="text-white/50">{s.carrier} · {s.mode}{s.tracking_no ? ` · ${s.tracking_no}` : ""}</span>
              </div>
              <p className="mt-1 text-xs text-white/70">{s.lines.map((l) => `${l.qty} x ${l.sku}`).join(", ")}</p>
              <ul className="mt-2 space-y-0.5 text-xs text-white/55">
                {[...s.status_history].reverse().map((h, i) => <li key={i}>{fmtDateTime(h.at)}: {statusLabel(h.status)}{h.location ? ` at ${h.location}` : ""}{h.note ? ` · ${h.note}` : ""}</li>)}
              </ul>
              {s.status === "delivered" && can("finance") && <p className="mt-2 text-xs text-white/60">Delivered shipments are invoiced in Treasury: <Link className="text-jb-soft hover:underline" to="/finance/sales-invoices">open sales invoices</Link></p>}
              {s.pod && (s.pod.source === "carrier"
                ? <p className="mt-2 text-xs">Proof of delivery: carrier confirmation (received by {s.pod.received_by || "consignee"})</p>
                : <p className="mt-2 text-xs">Proof of delivery: <FileLink file={s.pod} /> (received by {s.pod.received_by})</p>)}
              {s.tracking_no && <Tracking shipment={s} onChange={reload} />}
              {s.documents.map((d) => <p key={d.id} className="mt-1 text-xs"><FileLink file={d} /></p>)}
              {s.status === "cancelled" && <p className="mt-2 text-xs text-white/60">Cancelled: {s.cancel_reason}. The stock is back on the order.</p>}
              {edit && s.status !== "delivered" && s.status !== "cancelled" && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {can("logistics", "approve") && <Button variant="danger" data-testid="cancel-shipment" onClick={() => setDlg({ kind: "cancelship", ship: s })}>Cancel shipment</Button>}
                  <Button variant="ghost" onClick={() => setDlg({ kind: "status", ship: s })}>Update status</Button>
                  <Button onClick={() => setDlg({ kind: "pod", ship: s })}>Upload proof of delivery</Button>
                  <Button variant="ghost" onClick={() => setDlg({ kind: "doc", ship: s })}>Attach document</Button>
                </div>
              )}
            </div>
          ))}
        </Card>
        <Card title="Payments">
          {o.payments.length === 0 && <p className="text-sm text-white/40">No payments recorded.</p>}
          {o.payments.map((p) => (
            <div key={p.id} className="border-b border-white/[0.06] py-2.5 text-sm last:border-0">
              <div className="flex flex-wrap justify-between gap-2"><span>{fmtDay(p.received_date)} · {PAY_METHODS.find((m) => m.value === p.method)?.label || label(p.method)} · {p.bank_reference}</span><span className="font-semibold">{fmtMoney(p.amount_minor, p.currency)}</span></div>
              <p className="text-xs text-white/45">{p.source === "treasury" ? "Treasury receipt · " : ""}Invoice {p.invoice_no}{p.php_equivalent_minor ? ` · ${fmtMoney(p.php_equivalent_minor, "PHP")} at the BSP rate${p.fx_rate_date ? ` of ${fmtDay(p.fx_rate_date)}` : ""}` : ""} {p.proof && <FileLink file={p.proof} />}</p>
            </div>
          ))}
        </Card>
      </div>
      {(o.purchase_orders.length > 0 || o.purchase_requests.length > 0) && can("purchasing") && (
        <Card title="Procurement" className="mt-4">
          <ul className="space-y-1 text-sm">
            {o.purchase_requests.map((p) => <li key={p.id}><Link className="text-jb-soft hover:underline" to={`/purchasing/requests/${p.id}`}>{p.number}</Link> <Status value={p.status} /></li>)}
            {o.purchase_orders.map((p) => <li key={p.id}><Link className="text-jb-soft hover:underline" to={`/purchasing/orders/${p.id}`}>{p.number} · {p.supplier_name}</Link> <Status value={p.status} /> due {fmtDay(p.committed_date)}</li>)}
          </ul>
        </Card>
      )}
      <Card title="Timeline" className="mt-4">
        <ol className="space-y-2.5 border-l border-white/10 pl-4">
          {o.events.map((e, i) => (
            <li key={i} className="relative text-sm">
              <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-jb" aria-hidden />
              <p className="text-white/85">{daysInText(e.text)}</p>
              <p className="text-xs text-white/40">{fmtDateTime(e.at)} · {e.by?.name}</p>
            </li>
          ))}
        </ol>
      </Card>
      {dlg?.kind === "ship" && <ShipDialog order={o} onOpenChange={() => setDlg(null)} onDone={reload} />}
      {dlg?.kind === "cancelship" && <CancelShipmentDialog ship={dlg.ship} onOpenChange={() => setDlg(null)} onDone={reload} />}
      {dlg?.kind === "status" && <StatusDialog ship={dlg.ship} onOpenChange={() => setDlg(null)} onDone={reload} />}
      {dlg?.kind === "pod" && <UploadDialog title={`Proof of delivery: ${dlg.ship.number}`} description="Signed delivery receipt or photo. Marks the shipment delivered."
        path={`/logistics/shipments/${dlg.ship.id}/pod`} success="Delivered; proof stored with the order" onOpenChange={() => setDlg(null)} onDone={reload}
        fields={[{ name: "received_by", label: "Received by", required: true }, { name: "delivered_date", label: "Delivered on", type: "date", value: companyToday() }]} />}
      {dlg?.kind === "doc" && <UploadDialog title={`Attach document: ${dlg.ship.number}`} path={`/logistics/shipments/${dlg.ship.id}/documents`} success="Document attached"
        onOpenChange={() => setDlg(null)} onDone={reload}
        fields={[{ name: "kind", label: "Type", value: "delivery_document", options: [{ value: "delivery_document", label: "Delivery receipt" }, { value: "packing_list", label: "Packing list" }, { value: "bill_of_lading", label: "Bill of lading" }, { value: "commercial_invoice", label: "Commercial invoice" }] }]} />}
      {dlg?.kind === "commit" && <CommitDialog order={o} onOpenChange={() => setDlg(null)} onDone={reload} />}
      {dlg?.kind === "pay" && <PaymentDialog order={o} onOpenChange={() => setDlg(null)} onDone={reload} />}
    </>
  );
}

function Shipments() {
  const nav = useNavigate();
  const { data, loading, error } = useApi("/logistics/shipments");
  const [show, setShow] = useState("active");   // what is on the road first; delivered ones are one tap away
  const rows = data?.items?.filter((s) => show === "all" || (show === "delivered") === (s.status === "delivered"));
  return (
    <>
      <PageHeader title="Shipments" sub="Carrier status entered by hand; proof of delivery kept with each shipment." />
      <div className="mb-4"><Select aria-label="Show shipments" className="w-52" value={show} onChange={(e) => setShow(e.target.value)}
        options={[{ value: "active", label: "On the way" }, { value: "delivered", label: "Delivered" }, { value: "all", label: "All" }]} /></div>
      <DataTable rows={rows} empty={show === "active" ? "Nothing is on the way. Delivered shipments are under Delivered." : "No shipments."} loading={loading} error={error} exportDataset="shipments" onRowClick={(s) => nav(`/logistics/orders/${s.so_id}`)} columns={[
        { key: "number", label: "Shipment", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.number}</span> }, { key: "so_number", label: "Order", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.so_number}</span> },
        { key: "customer_name", label: "Customer" }, { key: "carrier", label: "Carrier", className: "whitespace-nowrap" },
        { key: "status", label: "Status", className: "whitespace-nowrap", render: (s) => <span className="flex gap-1"><Status value={s.status} />{s.delayed && s.status !== "delivered" && (s.committed_date >= companyToday() ? <Badge tone="amber">ETA after commitment</Badge> : <Badge tone="red">past due</Badge>)}</span> },
        { key: "committed_date", label: "Committed", className: "whitespace-nowrap", render: (r) => fmtDay(r.committed_date) }, { key: "delivered_date", label: "Delivered", className: "whitespace-nowrap", render: (r) => fmtDay(r.delivered_date) },
      ]} />
    </>
  );
}

function Payments() {
  const nav = useNavigate();
  const { data, loading, error } = useApi("/logistics/payments");
  return (
    <>
      <PageHeader title="Payments received" sub="Customer payments recorded with the invoice number and proof of payment." />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="payments" onRowClick={(p) => nav(`/logistics/orders/${p.so_id}`)} columns={[
        { key: "received_date", label: "Received", className: "whitespace-nowrap", render: (r) => fmtDay(r.received_date) }, { key: "customer_name", label: "Customer" }, { key: "so_number", label: "Order", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.so_number}</span> },
        { key: "invoice_no", label: "Invoice", className: "whitespace-nowrap" }, { key: "bank_reference", label: "Bank ref.", className: "whitespace-nowrap" },
        { key: "amount", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (p) => fmtMoney(p.amount_minor, p.currency) },
        { key: "proof", label: "Proof", render: (p) => (p.proof ? <FileLink file={p.proof} /> : <span className="text-white/30">history</span>) },
      ]} />
    </>
  );
}

export default function Logistics() {
  return (
    <>
      <SectionTabs tabs={[{ to: "/logistics", label: "Orders", end: true, also: ["/logistics/orders"] }, { to: "/logistics/shipments", label: "Shipments" }, { to: "/logistics/payments", label: "Payments" }]} />
      <Routes>
        <Route index element={<Orders />} />
        <Route path="orders/:id" element={<OrderDetail />} />
        <Route path="shipments" element={<Shipments />} />
        <Route path="payments" element={<Payments />} />
        {/* old addresses with saved links */}
        <Route path="orders" element={<Moved to="/logistics" />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}
