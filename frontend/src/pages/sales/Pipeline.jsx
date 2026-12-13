import LossReport from "@/pages/sales/pipeline/LossReport";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Plus, Search, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { localToday } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { useMyCompanies } from "@/lib/companies";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { CustomerPicker, FormDialog } from "@/components/biz";
import InfoTip from "@/components/ui/InfoTip";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import Board from "./pipeline/Board";
import BloomLaunchers from "@/components/bloom/BloomLaunchers";

/** `stage` is the column whose + was pressed: the deal starts there (a new lead or RFQ is set by the API itself). */
function NewOpportunity({ open, onOpenChange, onDone, stage }) {
  // SALES-23: a new deal starts in the person's own company currency (SGD for Singapore), not always PHP
  const home = useMyCompanies()[0]?.currency || "PHP";
  const blank = () => ({ customer_code: "", title: "", value: "", currency: home, reference: "" });
  const [f, setF] = useState(blank);
  useEffect(() => { if (open && !f.customer_code && !f.title) setF((x) => ({ ...x, currency: home })); }, [open, home]); // eslint-disable-line react-hooks/exhaustive-deps
  const [items, setItems] = useState([]);
  const [dupes, setDupes] = useState(null);  // P23: open deals like this one on the same customer
  useEffect(() => { setDupes(null); }, [f.customer_code, f.title]);
  const [busy, setBusy] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (!f.customer_code) { toast.error("Choose a customer"); return; }
    const rfq = items.length || f.reference || stage === "rfq" ? { reference: f.reference || null, items: items.filter((i) => i.sku && i.qty > 0) } : null;
    // P23 SOP: "avoid duplicate entries": the first Create asks the server for alike open deals; Create anyway skips it
    const anyway = !!dupes;
    let r;
    setBusy("save");
    try {
      const made = await api.post("/opportunities", {
        customer_code: f.customer_code, title: f.title, currency: f.currency,
        value_minor: f.value ? Math.round(parseFloat(f.value) * 100) : 0, rfq, check_duplicates: !anyway,
      });
      if (stage === "quoted") await api.patch(`/opportunities/${made.data.id}`, { stage });
      toast.success("Opportunity added");
      r = made;
    } catch (e) {
      const d = e?.response?.data?.detail;
      if (e?.response?.status === 409 && d?.code === "possible_duplicate") { setDupes(d); return; }
      toast.error(errorText(e));
      return;
    } finally {
      setBusy(null);
    }
    if (r) { onOpenChange(false); setF(blank()); setItems([]); setDupes(null); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New opportunity" busy={busy === "save"} onSubmit={submit}
      submitLabel={dupes ? "Create anyway" : "Save"} description="Log a lead, or a customer RFQ with the parts they asked for.">
      {dupes && (
        <div role="alert" className="rounded-xl bg-amber-400/10 p-3 text-[14px] text-amber-100" data-testid="possible-duplicate">
          <p className="font-semibold text-amber-200">{dupes.message}</p>
          <ul className="mt-2 grid gap-1.5">
            {dupes.matches.map((m) => (
              <li key={m.id} className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate">{m.number} · {m.title} <span className="text-amber-100/60">({m.owner || "no owner"})</span></span>
                <a href={`/sales?deal=${m.id}`} className="shrink-0 font-semibold text-jb-soft underline underline-offset-2">Open</a>
              </li>
            ))}
          </ul>
        </div>
      )}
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
function Summary({ mine, refresh }) {
  const [days, setDays] = useState("90");
  const [more, setMore] = useState(false);  // phones: the stage breakdown and range stay one tap away so the board is the first thing seen
  const start = localToday(new Date(Date.now() - (Number(days) - 1) * 86400000));
  const { data } = useApi("/opportunities/summary", { mine, start, refresh });
  // SALES-22: the export follows the range and My deals shown here, with stage names and local days
  const [busy, setBusy] = useState(false);
  const download = async () => {
    setBusy(true);
    try {
      const r = await api.get("/opportunities/export", { params: { mine, start, format: "xlsx" }, responseType: "blob" });
      const name = /filename="([^"]+)"/.exec(r.headers?.["content-disposition"] || "")?.[1] || "jbelite-pipeline.xlsx";
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const fig = (n, label, tone = "text-white", short) => (
    <div>
      <p className={`text-[24px] font-semibold leading-none tracking-tight tabular-nums md:text-[30px] ${tone}`}>{n ?? "–"}</p>
      <p className="mt-1.5 flex items-center gap-1 text-[13px] text-white/60">{short || label}<InfoTip label={label} /></p>
    </div>
  );
  return (
    <section aria-label="Pipeline summary" className="mb-4 rounded-[20px] bg-ink-800 p-4 md:p-5">
      <div className="grid grid-cols-4 items-end gap-x-3 gap-y-4 md:flex md:flex-wrap md:gap-x-8">
        {fig(data?.won, "Won")}
        {fig(data?.lost, "Lost")}
        {fig(data?.active, "Active")}
        {fig(data?.pass_through != null ? `${data.pass_through}%` : null, "Total pass-through rate", "text-jb-soft", "Passed")}
        <button type="button" data-compact aria-expanded={more} onClick={() => setMore((v) => !v)}
          className="col-span-4 min-h-11 rounded-full text-[13px] font-semibold text-jb-soft md:hidden">{more ? "Hide details" : "Range and stages"}</button>
        <div className={`${more ? "col-span-4 flex" : "hidden"} items-center gap-2 md:ml-auto md:flex`}>
          <Select aria-label="Date range" value={days} onChange={(e) => setDays(e.target.value)} options={RANGES} />
          <button type="button" onClick={download} disabled={busy} aria-busy={busy}
            className="rounded-full px-4 py-2 text-[14px] font-semibold text-white/75 hover:bg-white/[0.06] hover:text-white disabled:opacity-50">
            {busy ? "Exporting…" : "Export to XLS"}
          </button>
        </div>
      </div>
      {data && (
        <ol aria-label="Pass-through by stage" className={`${more ? "flex" : "hidden"} md:flex mt-4 flex-wrap items-center gap-x-6 gap-y-1.5 text-[13px]`}>
          <li className="-mr-4"><InfoTip label="Pass-through by stage" /></li>
          {data.steps.map((s) => (
            <li key={s.key} className="text-white/65">
              <span className="font-semibold text-white">{s.label}</span> {s.reached}
              {s.rate != null && <span className="text-white/50"> ({s.rate}% passed)</span>}
            </li>
          ))}
          {data.stale > 0 && <li className="text-amber-300">{data.stale} active not updated in {data.stale_days}+ days</li>}
        </ol>
      )}
      {data?.lost > 0 && <LossReport mine={mine} start={start} refresh={refresh} />}
    </section>
  );
}

/** All deals or My deals as a Rubber Segment of pressed buttons (P21 H2). */
function Segmented({ value, onChange, options }) {
  const items = options.map((o) => ({ value: String(o.value), label: o.label }));
  const pick = (v) => onChange(options.find((o) => String(o.value) === v).value);
  return <RubberSegment pressed fit size="sm" aria-label="Whose deals" items={items} value={String(value)} onChange={pick} />;
}

export default function Pipeline() {
  const { can, user } = useAuth();
  // a sales rep opens on their own deals; anyone's last choice is remembered
  const [sp] = useSearchParams();
  const [mine, setMineRaw] = useState(() => {
    const asked = sp.get("mine");  // ?mine=1 from a first screen wins
    if (asked === "1" || asked === "0") return asked === "1";
    if (sp.has("all") || sp.has("deal")) return false;  // a first-screen link to the team's deals or one deal
    const saved = localStorage.getItem("jb_pipeline_mine");
    return saved === null ? (user?.role_ids || []).includes("sales_rep") : saved === "1";
  });
  const setMine = (v) => { setMineRaw(v); localStorage.setItem("jb_pipeline_mine", v ? "1" : "0"); };
  const { data, error, reload } = useApi("/opportunities/board", { mine });
  const [adding, setAdding] = useState(null);  // the stage whose + was pressed, or "lead" for the header button
  const [tick, setTick] = useState(0);
  const [filter, setFilter] = useState({ q: "", stale: false });
  const onSaved = useCallback(() => setTick((t) => t + 1), []);
  const onAdd = useCallback((stage) => setAdding(stage), []);

  return (
    <>
      <PageHeader title="Sales pipeline" sub="Leads, customer RFQs, quotations and POs in one place. Drag a deal to move it to another stage."
        // SALES-31: on a phone the actions wrap (New opportunity on its own row, the two Bloom buttons side by side)
        // instead of scrolling off the right edge with nothing to say there is more
        actions={<div className="flex w-full flex-wrap gap-2 sm:w-auto max-sm:[&>button:first-child]:basis-full max-sm:[&>button]:flex-1">
          {can("sales", "create") && <Button onClick={() => setAdding("lead")}><Plus size={15} /> New opportunity</Button>}
          <BloomLaunchers />
        </div>} />
      <Alert>{error}</Alert>
      <Summary mine={mine} refresh={tick} />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-72">
          <Search size={15} aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-white/40" />
          <input aria-label="Search deals" type="search" value={filter.q} onChange={(e) => setFilter({ ...filter, q: e.target.value })} placeholder="Search deals"
            className="h-9 w-full rounded-full border-0 bg-white/[0.07] pl-9 pr-8 text-[14px] text-white outline-none placeholder:text-white/40 focus:ring-2 focus:ring-jb" />
          {filter.q && (
            <button type="button" aria-label="Clear search" onClick={() => setFilter({ ...filter, q: "" })}
              className="absolute right-2 top-1/2 grid h-5 w-5 -translate-y-1/2 place-items-center rounded-full text-white/50 hover:text-white"><X size={13} /></button>
          )}
        </div>
        <button type="button" aria-pressed={filter.stale} onClick={() => setFilter({ ...filter, stale: !filter.stale })}
          className={`h-9 rounded-full px-3.5 text-[13px] font-medium transition ${filter.stale ? "bg-amber-400/20 text-amber-300" : "bg-white/[0.07] text-white/65 hover:text-white"}`}>
          Quiet deals only
        </button>
        <div className="ml-auto">
          <Segmented value={mine} onChange={setMine} options={[{ value: false, label: "All deals" }, { value: true, label: "My deals" }]} />
        </div>
      </div>
      {data ? <Board data={data} reload={reload} onSaved={onSaved} filter={filter} onAdd={onAdd} />
        : <div className="h-[420px] animate-pulse rounded-[22px] bg-white/[0.04]" aria-busy="true" />}
      <NewOpportunity open={!!adding} stage={adding} onOpenChange={(o) => !o && setAdding(null)} onDone={() => { reload(); onSaved(); }} />
    </>
  );
}
