import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, exportUrl } from "@/lib/api";
import { fmtMoney, localToday, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { CustomerPicker, FormDialog, useAction } from "@/components/biz";
import { DealActions } from "./deals";

function NewOpportunity({ open, onOpenChange, onDone }) {
  const [f, setF] = useState({ customer_code: "", title: "", value: "", currency: "PHP", reference: "" });
  const [items, setItems] = useState([]);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (!f.customer_code) { toast.error("Choose a customer"); return; }
    const rfq = items.length || f.reference ? { reference: f.reference || null, items: items.filter((i) => i.sku && i.qty > 0) } : null;
    const r = await run("save", () => api.post("/opportunities", {
      customer_code: f.customer_code, title: f.title, currency: f.currency,
      value_minor: f.value ? Math.round(parseFloat(f.value) * 100) : 0, rfq,
    }), "Opportunity added");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New opportunity" busy={busy === "save"} onSubmit={submit}
      description="Log a lead, or a customer RFQ with the parts they asked for.">
      <CustomerPicker value={f.customer_code} onChange={(c) => setF({ ...f, customer_code: c.code, currency: c.currency || f.currency })} />
      <Input label="Title" required value={f.title} onChange={set("title")} placeholder="e.g. Change kits for Line 3" />
      <div className="grid grid-cols-2 gap-3">
        <Input label="Estimated value" inputMode="decimal" value={f.value} onChange={set("value")} />
        <Select label="Currency" value={f.currency} onChange={set("currency")} options={["PHP", "USD", "THB", "SGD"]} />
      </div>
      <Input label="Customer RFQ reference (optional)" value={f.reference} onChange={set("reference")} />
      <div className="space-y-2">
        <p className="text-xs font-medium text-white/60">RFQ items (optional)</p>
        {items.map((it, i) => (
          <div key={i} className="flex gap-2">
            <Input aria-label="SKU" className="flex-1" placeholder="SKU" value={it.sku}
              onChange={(e) => setItems(items.map((x, j) => (j === i ? { ...x, sku: e.target.value } : x)))} />
            <Input aria-label="Quantity" className="w-24" type="number" min="1" value={it.qty}
              onChange={(e) => setItems(items.map((x, j) => (j === i ? { ...x, qty: +e.target.value } : x)))} />
            <Button type="button" variant="ghost" aria-label="Remove item" onClick={() => setItems(items.filter((_, j) => j !== i))}><Trash2 size={14} /></Button>
          </div>
        ))}
        <Button type="button" variant="ghost" onClick={() => setItems([...items, { sku: "", qty: 1 }])}><Plus size={14} /> Add item</Button>
      </div>
    </FormDialog>
  );
}

const RANGES = [{ value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }, { value: "365", label: "Last 12 months" }];

/** Squadzip-style summary: Won / Lost / Active and how many deals pass each stage, for deals created in the range. */
function Summary({ mine }) {
  const [days, setDays] = useState("90");
  const start = localToday(new Date(Date.now() - (Number(days) - 1) * 86400000));
  const { data } = useApi("/opportunities/summary", { mine, start });
  const fig = (n, label, tone = "text-white") => (
    <div>
      <p className={`text-[40px] font-bold leading-none tracking-tight tabular-nums ${tone}`}>{n ?? "\u2013"}</p>
      <p className="mt-2 text-[14px] text-white/65">{label}</p>
    </div>
  );
  return (
    <section aria-label="Pipeline summary" className="mb-5 rounded-[20px] bg-ink-800 p-5">
      <div className="flex flex-wrap items-end gap-x-10 gap-y-5">
        {fig(data?.won, "Won")}
        {fig(data?.lost, "Lost")}
        {fig(data?.active, "Active")}
        {fig(data?.pass_through != null ? `${data.pass_through}%` : null, "Total pass-through rate", "text-jb-soft")}
        <div className="ml-auto flex items-center gap-2">
          <Select aria-label="Date range" value={days} onChange={(e) => setDays(e.target.value)} options={RANGES} />
          <a href={exportUrl("opportunities", "xlsx")} className="rounded-full px-4 py-2 text-[14px] font-semibold text-white/75 hover:bg-white/[0.06] hover:text-white">
            Export to XLS
          </a>
        </div>
      </div>
      {data && (
        <ol aria-label="Pass-through by stage" className="mt-5 flex flex-wrap gap-x-8 gap-y-2 text-[14px]">
          {data.steps.map((s) => (
            <li key={s.key} className="text-white/65">
              <span className="font-semibold text-white">{s.label}</span> {s.reached}
              {s.rate != null && <span className="text-white/50"> ({s.rate}% passed)</span>}
            </li>
          ))}
          {data.stale > 0 && <li className="text-amber-300">{data.stale} active not updated in {data.stale_days}+ days</li>}
        </ol>
      )}
    </section>
  );
}

export default function Pipeline() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [mine, setMine] = useState(false);
  const { data, error, reload } = useApi("/opportunities/board", { mine });
  const [open, setOpen] = useState(false);
  return (
    <>
      <PageHeader title="Sales pipeline" sub="Leads, customer RFQs, quotations and POs in one place."
        actions={<>
          <Button variant={mine ? "primary" : "ghost"} onClick={() => setMine(!mine)}>{mine ? "My deals" : "All deals"}</Button>
          {can("sales", "create") && <Button onClick={() => setOpen(true)}><Plus size={15} /> New opportunity</Button>}
        </>} />
      <Alert>{error}</Alert>
      <Summary mine={mine} />
      <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
        {data?.columns.map((col) => (
          <section key={col.key} className="card flex min-h-[200px] flex-col p-3" aria-label={col.label}>
            <header className="mb-3 px-1">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">{col.label}</h2>
                <span className="rounded-full bg-white/10 px-2 text-xs text-white/60">{col.count}</span>
              </div>
              <p className="mt-0.5 text-xs text-white/40">
                {Object.entries(col.value_by_currency).map(([c, v]) => fmtMoney(v, c)).join(" + ") || "-"}
              </p>
            </header>
            <ul className="space-y-2">
              {col.items.map((o) => (
                <li key={o.id} className={`rounded-xl transition ${o.stale ? "bg-amber-400/[0.12]" : "bg-black/30"}`}><div className="transition [contain-intrinsic-size:auto_150px] [content-visibility:auto] hover:bg-white/[0.06]">
                  <button type="button" onClick={() => nav(o.quotation_ids?.length ? `/sales/quotations/${o.quotation_ids.at(-1)}` : `/sales/customers/${o.customer_code}`)}
                    className="w-full p-3 pb-2 text-left">
                    <p className="text-sm font-medium leading-snug">{o.title}</p>
                    <p className="mt-1 text-xs text-white/50">{o.customer_name}</p>
                    <div className="mt-2 flex items-center justify-between text-xs">
                      <span className="text-white/70">{o.value_minor ? fmtMoney(o.value_minor, o.currency) : ""}</span>
                      <span className="text-white/35">{o.rfq ? "RFQ · " : ""}{timeAgo(o.updated_at)}</span>
                    </div>
                  </button>
                  {o.stale && <p className="px-3 pb-1 text-xs font-medium text-amber-300">Not updated in {data.stale_days}+ days</p>}
                  {o.stage !== "won" && <div className="px-3 pb-3"><DealActions deal={o} onChanged={reload} compact /></div>}
                </div></li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <NewOpportunity open={open} onOpenChange={setOpen} onDone={reload} />
    </>
  );
}
