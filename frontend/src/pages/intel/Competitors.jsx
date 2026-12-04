import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Plus, ScanSearch } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Empty, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, TextArea, useAction } from "@/components/biz";
import { COUNTRIES } from "./Briefs";

const lines = (s) => s.split("\n").map((x) => x.trim()).filter(Boolean);
const date = (iso) => (iso ? iso.slice(0, 10) : "-");

/** Create or edit a competitor (CMI-01, CMI-04). */
export function CompetitorForm({ open, onOpenChange, initial, onDone }) {
  const blank = { name: "", brands: "", hq_country: "", strengths: "", weaknesses: "", pricing_notes: "", performance_notes: "" };
  const [f, setF] = useState(blank);
  const [run, busy] = useAction();
  useEffect(() => {
    if (!open) return;
    setF(initial ? {
      name: initial.name, brands: (initial.brands || []).join(", "), hq_country: initial.hq_country || "",
      strengths: (initial.strengths || []).join("\n"), weaknesses: (initial.weaknesses || []).join("\n"),
      pricing_notes: initial.pricing_notes || "", performance_notes: initial.performance_notes || "",
    } : blank);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const body = {
      name: f.name, brands: f.brands.split(",").map((x) => x.trim()).filter(Boolean), hq_country: f.hq_country.toUpperCase() || null,
      strengths: lines(f.strengths), weaknesses: lines(f.weaknesses), pricing_notes: f.pricing_notes || null, performance_notes: f.performance_notes || null,
    };
    const r = await run("save", () => (initial ? api.put(`/intel/competitors/${initial.id}`, body) : api.post("/intel/competitors", body)),
      initial ? "Competitor updated" : "Competitor added");
    if (r) { onOpenChange(false); onDone?.(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title={initial ? "Edit competitor" : "New competitor"} busy={busy === "save"} onSubmit={submit} wide>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Name" required minLength={2} value={f.name} onChange={set("name")} className="sm:col-span-2" />
        <Input label="HQ country" maxLength={2} placeholder="e.g. DE" value={f.hq_country} onChange={set("hq_country")} />
      </div>
      <Input label="Brands" required hint="Comma separated, as customers say them on visits" value={f.brands} onChange={set("brands")} />
      <div className="grid gap-3 sm:grid-cols-2">
        <TextArea label="Strengths (one per line)" rows={3} value={f.strengths} onChange={set("strengths")} />
        <TextArea label="Weaknesses (one per line)" rows={3} value={f.weaknesses} onChange={set("weaknesses")} />
      </div>
      <TextArea label="Pricing" rows={2} value={f.pricing_notes} onChange={set("pricing_notes")} />
      <TextArea label="Equipment performance" rows={2} value={f.performance_notes} onChange={set("performance_notes")} />
    </FormDialog>
  );
}

function AddEquipment({ open, onOpenChange, competitors, onDone }) {
  const [q, setQ] = useState("");
  const [deb, setDeb] = useState("");
  useEffect(() => { const t = setTimeout(() => setDeb(q), 250); return () => clearTimeout(t); }, [q]);
  const { data: customers } = useApi(open && deb.length >= 2 ? "/customers" : null, { q: deb, limit: 20 });
  const blank = { mode: "customer", customer_code: "", prospect_name: "", country: "", company_id: "", competitor_id: "", model: "", qty: "1" };
  const [f, setF] = useState(blank);
  const [run, busy] = useAction();
  useEffect(() => { if (!open) { setF(blank); setQ(""); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const custs = customers?.items || customers || [];
  const submit = async () => {
    const body = { competitor_id: f.competitor_id, model: f.model, qty: parseInt(f.qty, 10) || 1,
      ...(f.mode === "customer" ? { customer_code: f.customer_code } : { prospect_name: f.prospect_name, country: f.country, company_id: f.company_id }) };
    const r = await run("save", () => api.post("/intel/competitor-equipment", body), "Equipment recorded");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Record competitor equipment" busy={busy === "save"} onSubmit={submit}
      description="Every addition is logged in the installed-base history (CMI-02).">
      <Select label="Account type" value={f.mode} onChange={set("mode")} options={[{ value: "customer", label: "Existing customer" }, { value: "prospect", label: "Prospect" }]} />
      {f.mode === "customer" ? (
        <>
          <Input label="Find customer" placeholder="Name or code" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select label="Customer" value={f.customer_code} onChange={set("customer_code")}
            placeholder={deb.length < 2 ? "Type at least 2 letters above" : custs.length ? "Choose a customer" : "No customers found"}
            options={custs.map((c) => ({ value: c.code, label: `${c.name} (${c.code})` }))} />
        </>
      ) : (
        <div className="grid gap-3 sm:grid-cols-3">
          <Input label="Prospect name" required value={f.prospect_name} onChange={set("prospect_name")} className="sm:col-span-3" />
          <Input label="Country" required maxLength={2} placeholder="e.g. MY" value={f.country} onChange={set("country")} />
          <Select label="Covering company" className="sm:col-span-2" value={f.company_id} onChange={set("company_id")} placeholder="Choose"
            options={["JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"]} />
        </div>
      )}
      <Select label="Competitor" value={f.competitor_id} onChange={set("competitor_id")} placeholder="Choose a competitor"
        options={(competitors || []).map((c) => ({ value: c.id, label: `${c.name} (${c.brands.join(", ")})` }))} />
      <div className="grid grid-cols-3 gap-3">
        <Input label="Model" required className="col-span-2" value={f.model} onChange={set("model")} placeholder="e.g. NX-700" />
        <Input label="Quantity" type="number" min={1} required value={f.qty} onChange={set("qty")} />
      </div>
    </FormDialog>
  );
}

function ChangeEquipment({ item, mode, onClose, onDone }) {
  const [qty, setQty] = useState("");
  const [reason, setReason] = useState("");
  const [replacedBy, setReplacedBy] = useState("");
  const [run, busy] = useAction();
  useEffect(() => { if (item) { setQty(String(item.qty)); setReason(""); setReplacedBy(""); } }, [item]);
  const submit = async () => {
    const r = mode === "qty"
      ? await run("s", () => api.patch(`/intel/competitor-equipment/${item.id}`, { qty: parseInt(qty, 10) }), "Quantity updated")
      : await run("s", () => api.post(`/intel/competitor-equipment/${item.id}/remove`, { reason, replaced_by: replacedBy || null }), "Marked as removed");
    if (r) { onClose(); onDone(); }
  };
  return (
    <FormDialog open={!!item} onOpenChange={(o) => !o && onClose()} busy={busy === "s"} onSubmit={submit}
      title={mode === "qty" ? "Change quantity" : "Mark as removed"} submitLabel={mode === "qty" ? "Save" : "Mark removed"}
      description={item ? `${item.customer_name}: ${item.brand} ${item.model}` : ""}>
      {mode === "qty" ? <Input label="Quantity" type="number" min={1} required value={qty} onChange={(e) => setQty(e.target.value)} /> : (
        <>
          <Input label="Reason" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Replaced by our TH-5800" />
          <Input label="Replaced by (optional)" value={replacedBy} onChange={(e) => setReplacedBy(e.target.value)} placeholder="Model or serial" />
        </>
      )}
    </FormDialog>
  );
}

function VisitIntel({ onDone }) {
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const { data, reload } = useApi("/intel/visit-intel", { q: q || undefined, limit: 8 });
  const [run, busy] = useAction();
  const read = async (v) => {
    const r = await run(v.id, () => api.post(`/intel/competitor-equipment/from-visit/${v.id}`), (res) => {
      const x = res.data;
      if (x.status === "applied") return `${x.changes.length} installed-base change(s) recorded`;
      if (x.status === "in_review") return "Sent to a manager to check";
      return "No competitor equipment mentioned";
    });
    if (r) { reload(); onDone(); }
  };
  const label = { applied: "Recorded", in_review: "In review", none: "Nothing found", rejected: "Rejected", running: "Reading" };
  return (
    <Card title="Visit intelligence" actions={<Input aria-label="Search visits" placeholder="Visit or customer" value={q} onChange={(e) => setQ(e.target.value)} className="w-56" />}>
      <p className="mb-3 text-xs text-white/50">Completed visits are read every evening. Read one now to record the competitor equipment its notes mention.</p>
      {!data?.items?.length ? <Empty>No visits with notes.</Empty> : (
        <ul className="divide-y divide-white/[0.06]" aria-label="Visits">
          {data.items.map((v) => (
            <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
              <span className="min-w-0">
                <Link to={`/field/visits/${v.id}`} className="font-mono text-xs text-white hover:underline">{v.number}</Link>
                <span className="ml-2 text-white/70">{v.customer_name}</span>
              </span>
              {v.extraction
                ? <Badge tone={v.extraction.status === "applied" ? "green" : v.extraction.status === "in_review" ? "amber" : "neutral"}>{label[v.extraction.status] || v.extraction.status}{v.extraction.changes?.length ? `: ${v.extraction.changes.length} change(s)` : ""}</Badge>
                : can("intel", "create") && <Button variant="ghost" className="px-3 py-1 text-xs" busy={busy === v.id} onClick={() => read(v)}><ScanSearch size={13} /> Read for competitors</Button>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** CMI-01 competitor database and installed base, CMI-02 changes per customer. */
export default function Competitors() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [sp] = useSearchParams();
  const account = sp.get("account") || "";
  const [q, setQ] = useState("");
  const [country, setCountry] = useState("");
  const [competitor, setCompetitor] = useState("");
  const [status, setStatus] = useState("installed");
  const [newComp, setNewComp] = useState(false);
  const [adding, setAdding] = useState(false);
  const [change, setChange] = useState({ item: null, mode: "qty" });
  const comps = useApi("/intel/competitors");
  const eq = useApi("/intel/competitor-equipment", { q: q || undefined, country: country || undefined, competitor_id: competitor || undefined, status, account: account || undefined, limit: 300 });
  const changes = useApi("/intel/installed-base/changes", { limit: 12, account: account || undefined });
  const refresh = () => { comps.reload(); eq.reload(); changes.reload(); };
  const canEdit = can("intel", "edit");
  return (
    <>
      <PageHeader title="Competitors" sub="Competitor equipment at each customer and prospect, by country, brand and model, and how it changes (CMI-01, CMI-02)."
        actions={can("intel", "create") && (<>
          <Button variant="ghost" onClick={() => setNewComp(true)}><Plus size={15} /> New competitor</Button>
          <Button onClick={() => setAdding(true)}><Plus size={15} /> Record equipment</Button>
        </>)} />
      <Alert>{comps.error || eq.error}</Alert>
      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Competitor list">
        {(comps.data?.items || []).map((c) => (
          <Link key={c.id} to={`/intel/competitors/${c.id}`} className="card block p-4 transition hover:bg-white/[0.04]">
            <p className="font-semibold text-white">{c.name}</p>
            <p className="text-xs text-white/50">{c.brands.join(", ")}{c.hq_country ? ` · HQ ${c.hq_country}` : ""}</p>
            <p className="mt-2 text-sm text-white/80"><span className="tabular-nums text-lg font-semibold text-white">{c.units}</span> units at {c.accounts} account(s)</p>
          </Link>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-end gap-2">
            <Input aria-label="Search installed base" placeholder="Search account, brand or model" className="w-full sm:w-72" value={q} onChange={(e) => setQ(e.target.value)} />
            <Select aria-label="Country" className="w-full sm:w-40" value={country} onChange={(e) => setCountry(e.target.value)} options={COUNTRIES} />
            <Select aria-label="Competitor" className="w-full sm:w-56" value={competitor} onChange={(e) => setCompetitor(e.target.value)}
              options={[{ value: "", label: "All competitors" }, ...(comps.data?.items || []).map((c) => ({ value: c.id, label: c.name }))]} />
            <Select aria-label="Status" className="w-full sm:w-36" value={status} onChange={(e) => setStatus(e.target.value)}
              options={[{ value: "installed", label: "Installed" }, { value: "removed", label: "Removed" }]} />
            {account && <Button variant="ghost" className="text-xs" onClick={() => nav("/intel/competitors")}>Clear account filter</Button>}
            {eq.data && <p className="pb-2 text-xs text-white/55" role="status">{eq.data.total} record(s)</p>}
          </div>
          <DataTable rows={eq.data?.items} loading={eq.loading} exportDataset={can("intel", "export") ? "competitor_equipment" : undefined}
            empty="No competitor equipment matches."
            columns={[
              { key: "customer_name", label: "Account", render: (e) => (
                <>{e.customer_code ? <Link to={`/sales/customers/${e.customer_code}`} className="text-white hover:underline">{e.customer_name}</Link> : <span className="text-white">{e.customer_name}</span>}
                  {e.prospect && <span className="ml-2"><Badge tone="blue">Prospect</Badge></span>}
                  <span className="block text-xs text-white/50">{e.country}</span></>
              ) },
              { key: "model", label: "Equipment", render: (e) => (<><span className="text-white">{e.brand} {e.model}</span><span className="block text-xs text-white/50">{e.competitor_name}</span></>) },
              { key: "qty", label: "Qty", render: (e) => <span className="tabular-nums">{e.qty}</span> },
              { key: "source", label: "Source", render: (e) => (e.visit_id ? <Link to={`/field/visits/${e.visit_id}`} className="text-jb-soft hover:underline">visit</Link> : e.source) },
              { key: "last_seen", label: "Last seen", render: (e) => <span className="whitespace-nowrap">{date(e.last_seen)}</span> },
              ...(canEdit && status === "installed" ? [{ key: "actions", label: <span className="sr-only">Actions</span>, render: (e) => (
                <span className="flex gap-1">
                  <Button variant="ghost" className="px-2 py-1 text-xs" aria-label={`Change quantity of ${e.brand} ${e.model} at ${e.customer_name}`} onClick={() => setChange({ item: e, mode: "qty" })}>Qty</Button>
                  <Button variant="ghost" className="px-2 py-1 text-xs" aria-label={`Mark ${e.brand} ${e.model} at ${e.customer_name} removed`} onClick={() => setChange({ item: e, mode: "remove" })}>Remove</Button>
                </span>
              ) }] : []),
            ]} />
        </div>
        <div className="space-y-4">
          <Card title="Recent changes">
            {!changes.data?.items?.length ? <Empty>No changes in the last 90 days.</Empty> : (
              <ul className="space-y-2.5 text-sm" aria-label="Installed base changes">
                {changes.data.items.map((c) => (
                  <li key={c.id}>
                    <p className="text-white/85"><span className="font-medium text-white">{c.customer_name}</span>{" "}
                      {c.kind === "added" ? `added ${c.qty_after} x` : c.kind === "removed" ? `removed ${c.qty_before} x` : `${c.qty_before} to ${c.qty_after} x`} {c.brand} {c.model}</p>
                    <p className="text-xs text-white/45">{fmtDateTime(c.at)} · {c.visit_id ? "from a visit" : c.source}{c.reason ? ` · ${c.reason}` : ""}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <VisitIntel onDone={refresh} />
        </div>
      </div>
      <CompetitorForm open={newComp} onOpenChange={setNewComp} onDone={(c) => nav(`/intel/competitors/${c.id}`)} />
      <AddEquipment open={adding} onOpenChange={setAdding} competitors={comps.data?.items} onDone={refresh} />
      <ChangeEquipment item={change.item} mode={change.mode} onClose={() => setChange({ item: null, mode: "qty" })} onDone={refresh} />
    </>
  );
}
