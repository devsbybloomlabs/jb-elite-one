import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Trophy, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import { toast } from "sonner";
import { Card, FormDialog, Status, fromMinor, useAction, LoadError } from "@/components/biz";
import { fmtDay } from "../dayText";
import { badPrice, priceMinor } from "./price";

export function Rfqs() {
  const nav = useNavigate();
  const { data, loading, error } = useApi("/purchasing/rfqs");
  return (
    <>
      <PageHeader title="Supplier RFQs" sub="Quotes from several suppliers compared side by side." />
      <DataTable rows={data?.items} loading={loading} error={error} onRowClick={(r) => nav(`/purchasing/rfqs/${r.id}`)} columns={[
        { key: "number", label: "No.", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.number}</span> },
        { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
        { key: "items", label: "Items", className: "min-w-[11rem]", render: (r) => r.lines.map((l, i) => <span key={l.sku + i}>{i > 0 && ", "}<span className="whitespace-nowrap">{l.qty} x {l.sku}</span></span>) },
        { key: "suppliers", label: "Replies", render: (r) => `${r.suppliers.filter((s) => s.status === "quoted").length} of ${r.suppliers.length}` },
        { key: "due_date", label: "Due", className: "whitespace-nowrap", render: (r) => fmtDay(r.due_date) },
        { key: "created_at", label: "Sent", className: "whitespace-nowrap", render: (r) => fmtDateTime(r.created_at) },
      ]} />
    </>
  );
}

function QuoteDialog({ rfq, supplier, onOpenChange, onDone }) {
  const [currency, setCurrency] = useState(supplier.currency || "USD");
  const [declined, setDeclined] = useState(false);
  const [rows, setRows] = useState(Object.fromEntries(rfq.lines.map((l) => {
    const q = supplier.quotes.find((x) => x.sku === l.sku);
    return [l.sku, { price: q ? fromMinor(q.unit_price_minor) : "", lead: q ? String(q.lead_time_days) : "" }];
  })));
  const [run, busy] = useAction();
  const submit = async () => {
    const bad = !declined && badPrice(Object.entries(rows).map(([sku, v]) => [sku, v.price]));
    if (bad) { toast.error(bad); return; }
    const lines = declined ? [] : Object.entries(rows).filter(([, v]) => v.price !== "").map(([sku, v]) => ({ sku, unit_price_minor: priceMinor(v.price), lead_time_days: parseInt(v.lead || "0", 10) }));
    if (await run("s", () => api.post(`/purchasing/rfqs/${rfq.id}/quotes/${supplier.supplier_code}`, { currency, lines, declined }), "Supplier quote saved")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Quote from ${supplier.name}`} description="Copy the figures from the supplier's email." busy={busy === "s"} onSubmit={submit}>
      <div className="flex items-end gap-4">
        <Select label="Currency" className="w-32" value={currency} onChange={(e) => setCurrency(e.target.value)} options={["USD", "PHP", "THB", "SGD"]} />
        <label className="flex items-center gap-2 pb-2.5 text-sm"><Checkbox checked={declined} onCheckedChange={(v) => setDeclined(!!v)} /> Supplier declined</label>
      </div>
      {!declined && rfq.lines.map((l) => (
        <div key={l.sku} className="grid grid-cols-[1fr_120px_110px] items-end gap-2">
          <p className="pb-2.5 text-sm"><span className="font-mono text-xs">{l.sku}</span> <span className="text-white/40">x {l.qty}</span></p>
          <Input label="Unit price" inputMode="decimal" value={rows[l.sku].price} onChange={(e) => setRows({ ...rows, [l.sku]: { ...rows[l.sku], price: e.target.value } })} />
          <Input label="Lead (days)" type="number" min="0" value={rows[l.sku].lead} onChange={(e) => setRows({ ...rows, [l.sku]: { ...rows[l.sku], lead: e.target.value } })} />
        </div>
      ))}
    </FormDialog>
  );
}

export function RfqDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: rfq, error, reload } = useApi(`/purchasing/rfqs/${id}`);
  const [quoting, setQuoting] = useState(null);
  const [cancelling, setCancelling] = useState(null);  // P25 (FLOW2-3): the reason, while the cancel dialog is open
  const [run, busy] = useAction();
  if (error) return <LoadError error={error} to="/purchasing/rfqs" back="Supplier RFQs" />;
  if (!rfq) return null;
  const quoted = rfq.suppliers.filter((s) => s.status === "quoted");
  const award = async (code) => {
    const r = await run(`aw-${code}`, () => api.post(`/purchasing/rfqs/${id}/award`, { supplier_code: code }), "Awarded, draft PO created");
    if (r) nav(`/purchasing/orders/${r.data.id}`);
  };
  return (
    <>
      <PageHeader title={<>Supplier <span className="whitespace-nowrap">{rfq.number}</span></>} sub={<>For <Link className="hover:underline" to={`/purchasing/requests/${rfq.purchase_request_id}`}>purchase request {rfq.purchase_request_number || ""}</Link>{rfq.sales_order && can("logistics") && <> (order <Link className="hover:underline" to={`/logistics/orders/${rfq.sales_order.id}`}>{rfq.sales_order.number}</Link>)</>} · replies due {fmtDay(rfq.due_date)}</>}
        actions={rfq.status === "open" && can("purchasing", "create") && <Button variant="ghost" onClick={() => setCancelling("")}>Cancel RFQ</Button>} />
      <div className="mb-4"><Status value={rfq.status} /></div>
      <FormDialog open={cancelling !== null} onOpenChange={(o) => !o && setCancelling(null)} title="Cancel this RFQ?" submitLabel="Cancel RFQ"
        busy={busy === "cancel"} description="The suppliers' replies are kept. The purchase request goes back to approved, so you can ask other suppliers or order directly."
        onSubmit={async () => { if (await run("cancel", () => api.post(`/purchasing/rfqs/${id}/cancel`, { comment: cancelling }), "RFQ cancelled")) { setCancelling(null); reload(); } }}>
        <Input label="Reason" required value={cancelling || ""} onChange={(e) => setCancelling(e.target.value)} placeholder="e.g. Every supplier declined" />
      </FormDialog>
      <Card title="Suppliers" className="mb-4">
        <ul className="divide-y divide-white/[0.06]">
          {rfq.suppliers.map((s) => (
            <li key={s.supplier_code} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <Link className="flex-1 font-medium hover:underline" to={`/purchasing/suppliers/${s.supplier_code}`}>{s.name}</Link>
              <Status value={s.status} />
              {rfq.status === "open" && can("purchasing", "edit") && <Button variant="ghost" onClick={() => setQuoting(s)}>{s.status === "quoted" ? "Edit quote" : "Enter quote"}</Button>}
              {rfq.status === "open" && s.status === "quoted" && can("purchasing", "create") && (
                <Button busy={busy === `aw-${s.supplier_code}`} onClick={() => award(s.supplier_code)}>Award</Button>
              )}
              {rfq.awarded_supplier === s.supplier_code && <Badge tone="green">awarded</Badge>}
            </li>
          ))}
        </ul>
      </Card>
      {quoted.length > 0 && (
        <Card title="Side-by-side comparison (PHP at BSP rate)">
          <div className="space-y-3 sm:hidden" data-testid="rfq-compare-cards">
            {quoted.map((s) => {
              const t = rfq.totals.find((x) => x.supplier_code === s.supplier_code);
              return (
                <div key={s.supplier_code} className="rounded-xl bg-inset p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2 font-medium">{s.name}{rfq.recommended === s.supplier_code && <Badge tone="green">best total</Badge>}</div>
                  <ul className="mt-2 space-y-1.5">
                    {rfq.comparison.map((row) => { const o = row.offers[s.supplier_code]; return (
                      <li key={row.sku} className="flex justify-between gap-2 text-xs"><span><span className="font-mono">{row.sku}</span> <span className="text-white/40">x {row.qty}</span></span>
                        <span className="text-right tabular-nums">{o ? <>{fmtMoney(o.unit_price_minor, o.currency)} <span className="text-white/40">{o.lead_time_days} days</span></> : <span className="text-white/30">no quote</span>}</span></li>); })}
                  </ul>
                  <p className="mt-2 flex justify-between border-t border-white/[0.06] pt-2 font-semibold"><span>Total (PHP)</span><span className="tabular-nums">{fmtMoney(t?.total_php_minor, "PHP")}{!t?.complete && <span className="ml-1 text-xs font-normal text-amber-300">incomplete</span>}</span></p>
                </div>
              );
            })}
          </div>
          <div className="hidden overflow-x-auto sm:block">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b border-white/[0.06] text-left text-xs uppercase tracking-wide text-white/40">
                  <th className="py-2 pr-3">Item</th>
                  {quoted.map((s) => <th key={s.supplier_code} className="px-3 py-2 text-right">{s.name}{rfq.recommended === s.supplier_code && <Badge tone="green">best total</Badge>}</th>)}
                </tr>
              </thead>
              <tbody>
                {rfq.comparison.map((row) => (
                  <tr key={row.sku} className="border-b border-white/[0.04]">
                    <td className="py-2.5 pr-3"><span className="font-mono text-xs">{row.sku}</span> <span className="text-white/40">x {row.qty}</span></td>
                    {quoted.map((s) => {
                      const o = row.offers[s.supplier_code];
                      return (
                        <td key={s.supplier_code} className="px-3 py-2.5 text-right tabular-nums">
                          {o ? <>
                            <span className="inline-flex items-center gap-1">{row.best_price === s.supplier_code && <Trophy size={12} className="text-emerald-300" aria-label="Lowest price" />}{fmtMoney(o.unit_price_minor, o.currency)}</span>
                            <span className="block text-xs text-white/40">{fmtMoney(o.unit_price_php_minor, "PHP")} · <span className="inline-flex items-center gap-0.5">{row.fastest === s.supplier_code && <Zap size={11} className="text-jb" aria-label="Fastest" />}{o.lead_time_days} days</span></span>
                          </> : <span className="text-white/30">no quote</span>}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr>
                  <td className="py-2.5 pr-3 font-semibold">Total</td>
                  {quoted.map((s) => {
                    const t = rfq.totals.find((x) => x.supplier_code === s.supplier_code);
                    return <td key={s.supplier_code} className="px-3 py-2.5 text-right font-semibold tabular-nums">{fmtMoney(t?.total_php_minor, "PHP")}{!t?.complete && <span className="block text-xs font-normal text-amber-300">incomplete</span>}</td>;
                  })}
                </tr>
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {quoting && <QuoteDialog rfq={rfq} supplier={quoting} onOpenChange={(o) => !o && setQuoting(null)} onDone={reload} />}
    </>
  );
}
