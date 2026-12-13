import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { FileSignature, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney, plural } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, TextArea, fromMinor, label, toMinor, useAction } from "@/components/biz";
import { dayCount, fmtDay, isoDay, listOf, useIsManager } from "./common";

const CURRENCIES = ["PHP", "THB", "SGD", "USD"];
// an early renewal keeps the old contract active (and covering) until its end; it no longer needs a renewal
const renewedEarly = (c) => c.status === "active" && !!c.renewed_to;
const renewalDue = (c) => c.status === "active" && !c.renewed_to && !!(c.renewal?.flagged_at || c.renewal?.stages?.length);
const daysTo = (d) => (d ? Math.round((new Date(`${d}T00:00:00`) - new Date(`${isoDay(new Date())}T00:00:00`)) / 86400000) : null);

function NewContract({ open, onOpenChange, onDone }) {
  const [q, setQ] = useState("");
  const { data: customers } = useApi(open ? "/service/customers" : null, { q: q || undefined });
  const today = isoDay(new Date());
  const yearOn = isoDay(new Date(Date.now() + 364 * 86400000));
  const blank = { customer_code: "", serials: [], start: today, end: yearOn, tier: "standard", pm_interval_days: "", value: "", currency: "PHP", notes: "" };
  const [f, setF] = useState(blank);
  useEffect(() => { if (!open) { setF(blank); setQ(""); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const { data: machines } = useApi(open && f.customer_code ? `/service/customers/${encodeURIComponent(f.customer_code)}/machines` : null);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const toggle = (s) => setF({ ...f, serials: f.serials.includes(s) ? f.serials.filter((x) => x !== s) : [...f.serials, s] });
  const submit = async () => {
    const r = await run("save", () => api.post("/service/contracts", {
      customer_code: f.customer_code, serials: f.serials, start: f.start, end: f.end, tier: f.tier,
      pm_interval_days: f.pm_interval_days ? Number(f.pm_interval_days) : null, value_minor: toMinor(f.value || 0), currency: f.currency, notes: f.notes || null,
    }), (res) => `Contract ${res.data.number} created`);
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New service contract" busy={busy === "save"} onSubmit={submit} submitLabel="Create contract"
      description="Machines under an active contract get a PM schedule and faster SLAs for premium tier.">
      <Input label="Find customer" placeholder="Name or code" value={q} onChange={(e) => setQ(e.target.value)} />
      <Select label="Customer" value={f.customer_code} placeholder="Choose a customer" onChange={(e) => setF({ ...f, customer_code: e.target.value, serials: [] })}
        options={listOf(customers).map((c) => ({ value: c.code, label: `${c.name} (${c.code})` }))} />
      {f.customer_code && (
        <fieldset>
          <legend className="mb-1.5 text-xs font-semibold text-white/60">Machines covered</legend>
          <div className="max-h-40 space-y-1 overflow-y-auto rounded-xl bg-ink-900 p-2">
            {!listOf(machines).length && <p className="p-1 text-sm text-white/55">No machines on record for this customer.</p>}
            {listOf(machines).map((m) => (
              <label key={m.serial_no} className="flex items-center gap-2 text-sm text-white/80">
                <input type="checkbox" className="h-4 w-4 accent-jb" checked={f.serials.includes(m.serial_no)} onChange={() => toggle(m.serial_no)} />
                {m.serial_no} <span className="text-white/55">{m.model}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Input label="Start" type="date" required value={f.start} onChange={set("start")} />
        <Input label="End" type="date" required value={f.end} onChange={set("end")} />
        <Select label="Tier" value={f.tier} onChange={set("tier")} options={[{ value: "standard", label: "Standard" }, { value: "premium", label: "Premium" }]} />
        <Input label="PM every (days)" type="number" min={7} value={f.pm_interval_days} onChange={set("pm_interval_days")} placeholder="Policy default" />
        <Input label="Contract value" inputMode="decimal" required value={f.value} onChange={set("value")} />
        <Select label="Currency" value={f.currency} onChange={set("currency")} options={CURRENCIES} />
      </div>
      <TextArea label="Notes" rows={2} value={f.notes} onChange={set("notes")} />
    </FormDialog>
  );
}

function Renew({ c, onOpenChange, onDone }) {
  const [f, setF] = useState({});
  useEffect(() => {
    if (!c) return;
    const s = new Date(`${c.end}T00:00:00`); s.setDate(s.getDate() + 1);
    const e = new Date(s); e.setFullYear(e.getFullYear() + 1); e.setDate(e.getDate() - 1);
    setF({ start: isoDay(s), end: isoDay(e), value: fromMinor(c.value_minor) });
  }, [c]);
  const [run, busy] = useAction();
  const submit = async () => {
    const r = await run("renew", () => api.post(`/service/contracts/${c.id}/renew`, { start: f.start || null, end: f.end, value_minor: toMinor(f.value || 0) }),
      (res) => `Renewed as ${res.data.number}`);
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={!!c} onOpenChange={onOpenChange} title={`Renew ${c?.number}`} busy={busy === "renew"} onSubmit={submit} submitLabel="Renew contract"
      description={`${c?.customer_name}. A new contract is created; this one keeps covering the machines until it ends.`}>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Start" type="date" value={f.start || ""} onChange={(e) => setF({ ...f, start: e.target.value })} />
        <Input label="End" type="date" required value={f.end || ""} onChange={(e) => setF({ ...f, end: e.target.value })} />
      </div>
      <Input label={`Value (${c?.currency || "PHP"})`} inputMode="decimal" required value={f.value || ""} onChange={(e) => setF({ ...f, value: e.target.value })} />
    </FormDialog>
  );
}

function Contracts() {
  const manager = useIsManager();
  const [status, setStatus] = useState("active");
  const [expiring, setExpiring] = useState("");
  const { data, error, loading, reload } = useApi("/service/contracts", { status: status || undefined, expiring_within: expiring || undefined });
  const [creating, setCreating] = useState(false);
  const [renewing, setRenewing] = useState(null);
  const [run, busy] = useAction();
  const [cancelling, setCancelling] = useState(null);
  const [reason, setReason] = useState("");
  const cancel = () => run("cancel", () => api.post(`/service/contracts/${cancelling.id}/cancel`, { reason }), `${cancelling.number} cancelled`)
    .then((r) => r && (setCancelling(null), setReason(""), reload()));
  const rows = listOf(data);
  const flagged = rows.filter((c) => renewalDue(c)).length;
  return (
    <section aria-label="Service contracts">
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="mr-auto">
          <h2 className="card-title">Service contracts</h2>
          <p className="card-sub">Renewal flags go up {flagged ? `(${flagged} now) ` : ""}ahead of the end date so nothing lapses.</p>
        </div>
        <Select aria-label="Contract status" className="w-full sm:w-36" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "", label: "Any status" }, "active", "renewed", "expired", "cancelled"].map((o) => (typeof o === "string" ? { value: o, label: label(o) } : o))} />
        <Select aria-label="Expiring" className="w-full sm:w-44" value={expiring} onChange={(e) => setExpiring(e.target.value)}
          options={[{ value: "", label: "Any end date" }, { value: "30", label: "Ends within 30 days" }, { value: "60", label: "Ends within 60 days" }, { value: "90", label: "Ends within 90 days" }]} />
        {manager && <Button onClick={() => setCreating(true)}><Plus size={15} /> New contract</Button>}
      </div>
      <Alert>{error}</Alert>
      <DataTable rows={data ? rows : undefined} loading={loading} empty="No contracts match."
        columns={[
          { key: "number", label: "No.", render: (c) => <span className="whitespace-nowrap font-mono text-xs text-white">{c.number}</span> },
          { key: "customer_name", label: "Customer", render: (c) => <><span className="text-white">{c.customer_name}</span><span className="block text-xs text-white/55">{c.serials?.length ? plural(c.serials.length, "machine") : "All machines"}</span></> },
          { key: "tier", label: "Tier", render: (c) => <Badge tone={c.tier === "premium" ? "blue" : "neutral"}>{c.tier}</Badge> },
          { key: "end", label: "Period", render: (c) => {
            const d = c.days_left ?? daysTo(c.end);
            return <span className="whitespace-nowrap">{fmtDay(c.start)}<span className="block">to {fmtDay(c.end)}</span>{c.status === "active" && d != null && d <= 60 && <span className={`block text-xs ${d < 0 ? "text-red-300" : "text-amber-300"}`}>{d < 0 ? "ended" : `${dayCount(d, "day")} left`}</span>}</span>;
          } },
          { key: "value_minor", label: "Value", className: "text-right", render: (c) => <span className="tabular-nums">{fmtMoney(c.value_minor, c.currency)}</span> },
          { key: "status", label: "Status", render: (c) => <span className="flex flex-wrap gap-1"><Status value={c.status} />{renewedEarly(c) && <Badge tone="green">renewed</Badge>}{renewalDue(c) && <Badge tone="amber">{`renewal due${c.renewal.stage ? ` (${c.renewal.stage}d)` : ""}`}</Badge>}</span> },
          { key: "act", label: "", className: "text-right", render: (c) => manager && c.status === "active" && (
            <span className="inline-flex gap-1">
              {!c.renewed_to && <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setRenewing(c)}><FileSignature size={13} /> Renew</Button>}
              <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setCancelling(c)}>Cancel</Button>
            </span>
          ) },
        ]} />
      <NewContract open={creating} onOpenChange={setCreating} onDone={reload} />
      <Renew c={renewing} onOpenChange={(o) => !o && setRenewing(null)} onDone={reload} />
      <FormDialog open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)} title={`Cancel ${cancelling?.number}?`}
        submitLabel="Cancel contract" busy={busy === "cancel"} onSubmit={cancel} description="Its machines lose contract SLAs, and PM schedules covered only by this contract are paused.">
        <Input label="Reason" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      </FormDialog>
    </section>
  );
}

function EditPm({ pm, onOpenChange, onDone }) {
  const [f, setF] = useState({});
  useEffect(() => { if (pm) setF({ next_due: pm.next_due || "", interval_days: pm.interval_days || "" }); }, [pm]);
  const [run, busy] = useAction();
  const submit = async () => {
    const r = await run("pm", () => api.patch(`/service/pm/${pm.id}`, { next_due: f.next_due || null, interval_days: f.interval_days ? Number(f.interval_days) : null }), "PM schedule updated");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={!!pm} onOpenChange={onOpenChange} title={`PM for ${pm?.serial_no}`} busy={busy === "pm"} onSubmit={submit}>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Next due" type="date" required value={f.next_due || ""} onChange={(e) => setF({ ...f, next_due: e.target.value })} />
        <Input label="Every (days)" type="number" min={7} value={f.interval_days || ""} onChange={(e) => setF({ ...f, interval_days: e.target.value })} />
      </div>
    </FormDialog>
  );
}

/** SVC-09 / SVC-11: PM calendar, the work order it opens and the parts quotation prepared ahead of it. */
function Pm() {
  const manager = useIsManager();
  const [params] = useSearchParams();
  const q = params.get("q") || "";  // approvals link here with the machine's serial
  const w = params.get("within");   // e.g. ?within=21 or ?within=all
  const [within, setWithin] = useState(w === "all" ? "" : ["21", "60", "180"].includes(w) ? w : q ? "" : "60");
  const { data, error, loading, reload } = useApi("/service/pm", { due_within: within || undefined, q: q || undefined });
  const [editing, setEditing] = useState(null);
  const [run, busy] = useAction();
  const openWo = (p) => run(`wo-${p.id}`, () => api.post(`/service/pm/${p.id}/work-order`), (r) => `PM work order ${r.data?.number || ""} opened`).then((r) => r && reload());
  const quote = (p) => run(`q-${p.id}`, () => api.post(`/service/pm/${p.id}/quote`), "Parts quotation prepared").then((r) => r && reload());
  const rows = listOf(data);
  return (
    <section aria-label="Preventive maintenance" className="mb-8">
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="mr-auto">
          <h2 className="card-title">Preventive maintenance</h2>
          <p className="card-sub">Reminders go out, the PM work order opens and the parts quotation is prepared ahead of each visit.</p>
        </div>
        <Select aria-label="Due within" className="w-full sm:w-44" value={within} onChange={(e) => setWithin(e.target.value)}
          options={[{ value: "21", label: "Due in 21 days" }, { value: "60", label: "Due in 60 days" }, { value: "180", label: "Due in 180 days" }, { value: "", label: "All machines" }]} />
      </div>
      <Alert>{error}</Alert>
      <DataTable rows={data ? rows : undefined} loading={loading} empty="No PM due in this window."
        columns={[
          { key: "serial_no", label: "Machine", render: (p) => <><span className="whitespace-nowrap font-mono text-xs text-white">{p.serial_no}</span><span className="block whitespace-nowrap text-xs text-white/55">{p.model}</span>{p.status === "paused" && <span title={p.paused?.reason || ""}><Badge tone="amber">paused</Badge></span>}</> },
          { key: "customer_name", label: "Customer" },
          { key: "next_due", label: "Next PM", render: (p) => {
            const d = daysTo(p.next_due);
            return <span className="whitespace-nowrap">{fmtDay(p.next_due)}{d != null && <span className={`block text-xs ${d < 0 ? "text-red-300" : d <= 21 ? "text-amber-300" : "text-white/55"}`}>{d < 0 ? `${dayCount(-d, "day")} overdue` : d === 0 ? "today" : `in ${dayCount(d, "day")}`}</span>}</span>;
          } },
          { key: "last_done", label: "Last done", render: (p) => <span className="whitespace-nowrap">{fmtDay(p.last_done)}</span> },
          { key: "work_order_id", label: "Work order", render: (p) => (p.work_order_id
            ? <Link className="whitespace-nowrap text-jb-soft hover:underline" to={`/service/work-orders/${p.work_order_id}`}>{p.work_order_number || "Open"}</Link>
            : <span className="text-white/55">Not yet</span>) },
          { key: "quote", label: "Parts quote", render: (p) => (p.quote
            ? <span className="flex flex-wrap items-center gap-1">
                {p.quote.id ? <Link className="font-mono text-xs text-jb-soft hover:underline" to={`/sales/quotations/${p.quote.id}`}>{p.quote.number}</Link> : <span className="font-mono text-xs">{p.quote.number}</span>}
                <Status value={p.quote.status} />
                {p.quote.approval_id && p.quote.status === "pending_approval" && <Link className="text-xs text-jb-soft hover:underline" to={`/approvals/${p.quote.approval_id}`}>Review approval</Link>}
              </span>
            : <span className="text-white/55">Not yet</span>) },
          { key: "act", label: "", className: "text-right", render: (p) => manager && (
            <span className="inline-flex flex-wrap justify-end gap-1">
              {!p.work_order_id && <Button variant="ghost" className="px-2 py-1 text-xs" busy={busy === `wo-${p.id}`} onClick={() => openWo(p)}>Open work order</Button>}
              {!p.quote && <Button variant="ghost" className="px-2 py-1 text-xs" busy={busy === `q-${p.id}`} onClick={() => quote(p)}>Prepare quote</Button>}
              <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setEditing(p)}>Edit</Button>
            </span>
          ) },
        ]} />
      <EditPm pm={editing} onOpenChange={(o) => !o && setEditing(null)} onDone={reload} />
    </section>
  );
}

export default function PmContracts() {
  return (
    <>
      <PageHeader title="PM and contracts" sub="Service contracts, renewals and the preventive maintenance calendar." />
      <Pm />
      <Contracts />
    </>
  );
}
