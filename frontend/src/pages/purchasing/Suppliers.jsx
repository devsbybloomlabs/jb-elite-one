import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, Status, useAction, LoadError } from "@/components/biz";
import { fmtDay } from "../dayText";

const BAND = { A: "green", B: "amber", C: "red" };

function AddSupplier({ onOpenChange, onDone }) {
  const [f, setF] = useState({ name: "", country: "", email: "", lead_time_days: "", currency: "USD" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const body = { ...f, lead_time_days: f.lead_time_days === "" ? null : parseInt(f.lead_time_days, 10), country: f.country || null, email: f.email || null };
    if (await run("s", () => api.post("/purchasing/suppliers", body), (res) => `Supplier ${res.data.code} added`)) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Add supplier" busy={busy === "s"} onSubmit={submit} submitLabel="Add supplier">
      <Input label="Name" required value={f.name} onChange={set("name")} />
      <div className="grid grid-cols-2 gap-3">
        <Input label="Country (2 letters)" maxLength={2} value={f.country} onChange={set("country")} />
        <Select label="Currency" value={f.currency} onChange={set("currency")} options={["USD", "PHP", "THB", "SGD"]} />
        <Input label="Email" type="email" value={f.email} onChange={set("email")} />
        <Input label="Standard lead time (days)" type="number" min="0" value={f.lead_time_days} onChange={set("lead_time_days")} />
      </div>
    </FormDialog>
  );
}

export function Suppliers() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const { data, loading, error, reload } = useApi("/purchasing/suppliers", { q: dq || undefined });
  const { data: sc } = useApi("/purchasing/scorecards");
  const [adding, setAdding] = useState(false);
  const byCode = Object.fromEntries((sc?.items || []).map((r) => [r.supplier_code, r]));
  return (
    <>
      <PageHeader title="Suppliers" sub="Everyone we buy from, with score and open purchase orders."
        actions={can("purchasing", "create") && <Button onClick={() => setAdding(true)}><Plus size={15} /> Add supplier</Button>} />
      <div className="mb-4"><Input aria-label="Search suppliers" placeholder="Search name, code or country" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" /></div>
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="suppliers" onRowClick={(s) => nav(`/purchasing/suppliers/${s.code}`)} empty="No suppliers match."
        columns={[
          { key: "name", label: "Supplier", render: (s) => <span>{s.name}<span className="block text-xs text-white/40">{s.code} · {s.country || "-"}</span></span> },
          { key: "email", label: "Contact", render: (s) => s.email || "-" },
          { key: "lead", label: "Lead time", className: "whitespace-nowrap text-right tabular-nums", render: (s) => (s.lead_time_days ? `${s.lead_time_days} days` : "-") },
          { key: "score", label: "Score", className: "whitespace-nowrap", render: (s) => { const c = byCode[s.code]; return c?.score == null ? "-" : <span className="inline-flex items-center gap-1.5"><span className="font-semibold tabular-nums">{Math.round(c.score)}</span>{c.band && <Badge tone={BAND[c.band]}>{c.band}</Badge>}</span>; } },
          { key: "open_pos", label: "Open POs", className: "whitespace-nowrap text-right tabular-nums" },
        ]} />
      {adding && <AddSupplier onOpenChange={setAdding} onDone={reload} />}
    </>
  );
}

export function SupplierDetail() {
  const { code } = useParams();
  const { data: s, error } = useApi(`/purchasing/suppliers/${code}`);
  const { data: sc } = useApi("/purchasing/scorecards");
  if (error) return <LoadError error={error} to="/purchasing/suppliers" back="Suppliers" />;
  if (!s) return null;
  const card = (sc?.items || []).find((r) => r.supplier_code === code);
  return (
    <>
      <PageHeader title={s.name} sub={`${s.code}${s.country ? ` · ${s.country}` : ""}`} />
      <Card className="mb-4">
        <KeyVals items={[["Contact email", s.email], ["Standard lead time", s.lead_time_days ? `${s.lead_time_days} days` : null], ["Currency", s.currency],
          ["Score", card?.score == null ? null : `${Math.round(card.score)} (${card.band})`], ["On time", card?.on_time_pct == null ? null : `${card.on_time_pct}%`],
          ["Open flags", card?.open_flags]]} />
        <p className="mt-3 text-xs text-white/50"><Link className="text-jb-soft hover:underline" to="/purchasing/scorecards">Full scorecards and delay buffers</Link></p>
      </Card>
      <DataTable rows={s.purchase_orders} empty="No purchase orders yet." onRowClick={null} columns={[
        { key: "number", label: "PO", render: (p) => <Link className="font-mono text-xs text-jb-soft hover:underline" to={`/purchasing/orders/${p.id}`}>{p.number}</Link> },
        { key: "status", label: "Status", render: (p) => <Status value={p.status} /> },
        { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (p) => fmtMoney(p.total_minor, p.currency) },
        { key: "committed_date", label: "Committed delivery", className: "whitespace-nowrap", render: (p) => fmtDay(p.committed_date) },
      ]} />
    </>
  );
}
