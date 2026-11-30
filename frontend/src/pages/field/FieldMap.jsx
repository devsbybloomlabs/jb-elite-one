import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FormDialog, useAction } from "@/components/biz";
import MapView from "./MapView";

const METRICS = [
  { key: "revenue", label: "Revenue (12m)" },
  { key: "visits", label: "Visits (90d)" },
  { key: "missed", label: "Missed opportunities" },
];
const php = (m) => fmtMoney(Math.round((m || 0) / 100) * 100, "PHP").replace(/\.00$/, "");

function NewTerritory({ open, onOpenChange, onDone }) {
  const { user } = useAuth();
  const companies = (user?.company_ids || []).includes("*") ? ["JBE-PH", "JBE-TH", "JBE-SG"] : user?.company_ids || [];
  const { data: reps } = useApi(open ? "/field/visits/reps" : null);
  const [f, setF] = useState({ name: "", company_id: companies[0] || "", rep_id: "", codes: [] });
  const [q, setQ] = useState("");
  // searched server-side so companies with hundreds of customers still list the one you want
  const { data: customers } = useApi(open ? "/customers" : null, { company_id: f.company_id, q: q || undefined, limit: 100 });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const list = (customers?.items || []).filter((c) => c.company_id === f.company_id);
  const toggle = (code) => setF({ ...f, codes: f.codes.includes(code) ? f.codes.filter((c) => c !== code) : [...f.codes, code] });
  const submit = async () => {
    const r = await run("save", () => api.post("/field/territories", {
      name: f.name, company_id: f.company_id, rep_id: f.rep_id || null, customer_codes: f.codes,
    }), "Territory saved");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New territory" busy={busy === "save"} onSubmit={submit}
      description="Group customers into a territory and give it an owner.">
      <Input label="Name" required value={f.name} onChange={set("name")} />
      <div className="grid grid-cols-2 gap-3">
        <Select label="Company" value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value, codes: [] })} options={companies} />
        <Select label="Rep" value={f.rep_id} onChange={set("rep_id")} placeholder="Unassigned"
          options={(reps?.items || []).map((u) => ({ value: u.id, label: u.name }))} />
      </div>
      <fieldset>
        <legend className="mb-1.5 text-xs font-semibold text-white/60">Customers{f.codes.length ? ` (${f.codes.length} selected)` : ""}</legend>
        <Input label="Search customers" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or code" />
        <div className="max-h-48 space-y-1 overflow-y-auto rounded-xl bg-ink-900 p-2">
          {list.map((c) => (
            <label key={c.code} className="flex items-center gap-2 text-sm text-white/80">
              <input type="checkbox" className="h-4 w-4 accent-[#1F99DD]" checked={f.codes.includes(c.code)} onChange={() => toggle(c.code)} />
              {c.name} <span className="text-white/40">{c.code}</span>
            </label>
          ))}
        </div>
      </fieldset>
    </FormDialog>
  );
}

export default function FieldMap() {
  const { can } = useAuth();
  const [metric, setMetric] = useState("revenue");
  const [territory, setTerritory] = useState("");
  const [country, setCountry] = useState("");
  const [open, setOpen] = useState(false);
  const { data: ters, reload: reloadTers } = useApi("/field/territories");
  const { data, error, reload } = useApi("/field/map", { territory_id: territory || undefined, country: country || undefined });
  const colors = useMemo(() => Object.fromEntries((ters?.items || []).map((t) => [t.id, t.color])), [ters]);
  const points = useMemo(() => data?.points || [], [data]);
  const { data: all } = useApi("/field/map");
  const countries = useMemo(() => [...new Set((all?.points || []).map((p) => p.country).filter(Boolean))].sort(), [all]);
  const [run, busy] = useAction();
  const [toRemove, setToRemove] = useState(null);
  const removeTerritory = () => run("del", () => api.delete(`/field/territories/${toRemove.id}`), `Removed ${toRemove.name}`)
    .then((r) => r && (setToRemove(null), reloadTers(), reload()));
  const { heat, markers } = useMemo(() => {
    const pinned = points.filter((p) => p.lat != null);
    const val = (p) => (metric === "revenue" ? p.revenue_12m_php_minor : metric === "visits" ? p.visits_90d : p.flags.length);
    const max = Math.max(1, ...pinned.map(val));
    const maxRev = Math.max(1, ...pinned.map((x) => x.revenue_12m_php_minor));
    return {
      heat: pinned.filter((p) => val(p) > 0).map((p) => [p.lat, p.lng, 0.25 + 0.75 * (val(p) / max)]),
      markers: pinned.map((p) => ({
        key: p.code, lat: p.lat, lng: p.lng, color: (p.territory && colors[p.territory.id]) || "#8A8F98",
        radius: 5 + 9 * Math.sqrt(p.revenue_12m_php_minor / maxRev),
        ring: p.flags.length ? "#F31260" : null,
        popup: (
          <div className="space-y-0.5 text-xs">
            <p className="text-sm font-semibold">{p.name}</p>
            <p>{p.territory?.name || "No territory"} · {p.owner || "no owner"}</p>
            <p>Revenue 12m: {php(p.revenue_12m_php_minor)} ({p.orders_12m} orders)</p>
            <p>Visits 90d: {p.visits_90d}{p.days_since_visit == null ? " · never visited" : p.days_since_visit === 0 ? " · last today" : ` · last ${p.days_since_visit}d ago`}</p>
            <p>Penetration: {p.penetration_pct}% ({p.categories_bought.join(", ") || "none"})</p>
            {p.flags.map((f) => <p key={f} style={{ color: "#c0143c" }}>{f}</p>)}
            <Link to={`/sales/customers/${p.code}`}>Open customer</Link>
          </div>
        ),
      })),
    };
  }, [points, metric, colors]);
  return (
    <>
      <PageHeader title="Customer heat map" sub="Accounts, territories and penetration across the Philippines and the region (SAL-11)."
        actions={can("field", "approve") && <Button variant="ghost" onClick={() => setOpen(true)}><Plus size={15} /> New territory</Button>} />
      <Alert>{error}</Alert>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Heat metric">
          {METRICS.map((m) => (
            <Button key={m.key} variant={metric === m.key ? "primary" : "ghost"} onClick={() => setMetric(m.key)}>{m.label}</Button>
          ))}
        </div>
        <Select aria-label="Territory" className="w-full sm:w-56" value={territory} onChange={(e) => setTerritory(e.target.value)} placeholder="All territories"
          options={[{ value: "", label: "All territories" }, ...(ters?.items || []).map((t) => ({ value: t.id, label: t.name }))]} />
        <Select aria-label="Country" className="w-full sm:w-40" value={country} onChange={(e) => setCountry(e.target.value)} placeholder="All countries"
          options={[{ value: "", label: "All countries" }, ...countries]} />
      </div>
      <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
        <div className="space-y-3">
          <MapView label="Customer heat map" markers={markers} heat={heat} height={520} />
          {data && !points.length && <p role="status" className="text-sm text-white/50">No customers match these filters.</p>}
          <p className="text-xs text-white/40">
            Dot size is 12-month revenue, colour is territory, a red ring marks a flagged account.
            {data?.unpinned ? ` ${data.unpinned} customer(s) have no map pin yet; the first on-site check-in places them.` : ""}
          </p>
        </div>
        <div className="space-y-5">
          <Card title="Territories">
            <ul className="space-y-3 text-sm">
              {(data?.territories || []).map((t) => (
                <li key={t.name} className="rounded-xl bg-ink-900 p-3">
                  <div className="flex items-center justify-between">
                    <p className="font-semibold">{t.name}</p>
                    <span className="flex items-center gap-2 text-xs text-white/50">{t.customers} accounts
                      {t.id && can("field", "approve") && (
                        <Button variant="ghost" aria-label={`Remove territory ${t.name}`} onClick={() => setToRemove(t)}>
                          <Trash2 size={13} />
                        </Button>
                      )}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-white/60">{php(t.revenue_12m_php_minor)} · {t.visits_90d} visits (90d) · {t.penetration_pct}% penetration{t.flagged ? ` · ${t.flagged} flagged` : ""}</p>
                  <div className="mt-2 h-1.5 rounded-full bg-white/10" aria-hidden><div className="h-1.5 rounded-full bg-jb" style={{ width: `${t.penetration_pct}%` }} /></div>
                </li>
              ))}
            </ul>
          </Card>
          <Card title={<span className="flex items-center gap-2"><AlertTriangle size={16} className="text-amber-300" /> Missed opportunities</span>}>
            {!data?.missed?.length && <p className="text-sm text-white/40">Nothing flagged.</p>}
            <ul className="space-y-3 text-sm">
              {(data?.missed || []).slice(0, 12).map((m) => (
                <li key={m.code}>
                  <Link to={`/sales/customers/${m.code}`} className="font-semibold text-jb-soft hover:underline">{m.name}</Link>
                  <span className="text-xs text-white/40"> · {m.owner || "no owner"}</span>
                  <ul className="mt-1 list-disc pl-5 text-xs text-white/65">{m.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      <FormDialog open={!!toRemove} onOpenChange={(o) => !o && setToRemove(null)} title={`Remove ${toRemove?.name}?`}
        submitLabel="Remove territory" busy={busy === "del"} onSubmit={removeTerritory}
        description="Its customers become unassigned. Visits, orders and history are not affected." />
      <NewTerritory open={open} onOpenChange={setOpen} onDone={() => { reloadTers(); reload(); }} />
    </>
  );
}
