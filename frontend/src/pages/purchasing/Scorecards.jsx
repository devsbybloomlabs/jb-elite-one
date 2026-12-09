import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { fmtWhole } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader } from "@/components/ui";
import { Card, FormDialog, useAction } from "@/components/biz";
import DataTable from "@/components/ui/DataTable";

/** Supplier scorecards with delay buffers and performance flags, plus customer scorecards (PUR-04, PUR-07, PUR-08). */

const BAND = { A: "green", B: "amber", C: "red" };
const score = (v) => (v == null ? "-" : Math.round(v));
const php = (m) => fmtWhole(m, "PHP");

function Resolve({ flag, onOpenChange, onDone }) {
  const [note, setNote] = useState("");
  const [run, busy] = useAction();
  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Resolve flag: ${flag.supplier_name}`} description={flag.text}
      busy={busy === "r"} submitLabel="Resolve"
      onSubmit={() => run("r", () => api.post(`/purchasing/supplier-flags/${flag.id}/resolve`, { note }), "Flag resolved").then((r) => { if (r) { onOpenChange(false); onDone(); } })}>
      <Input label="What was agreed with the supplier" value={note} onChange={(e) => setNote(e.target.value)} required minLength={3} />
    </FormDialog>
  );
}

function CustomerScorecards() {
  const [q, setQ] = useState("");
  const { data, error, loading } = useApi("/intel/scorecards/customers", { q: q || undefined, limit: 100 });
  return (
    <Card title="Customer scorecards" className="mt-6">
      <div className="mb-3 max-w-xs"><Input label="Search customers" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <Alert>{error}</Alert>
      <DataTable rows={data?.items?.map((r) => ({ ...r, id: r.customer_code }))} loading={loading} empty="No customers with orders or paid invoices."
        columns={[
          { key: "name", label: "Customer", render: (r) => <Link className="text-jb-soft hover:underline" to={r.link}>{r.customer_name || r.customer_code}</Link> },
          { key: "score", label: "Score", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums font-semibold">{score(r.score)}</span> },
          { key: "band", label: "Band", render: (r) => r.band && <Badge tone={BAND[r.band]}>{r.band}</Badge> },
          { key: "payment", label: "Payment", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{score(r.payment)}<span className="block text-[11px] text-white/40">{r.avg_days_late == null ? "no paid invoices" : `${r.avg_days_late} days late avg`}</span></span> },
          { key: "revenue", label: "Revenue", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{score(r.revenue)}<span className="block text-[11px] text-white/40">{php(r.revenue_12m_minor)} 12m</span></span> },
          { key: "growth", label: "Growth", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{score(r.growth)}<span className="block text-[11px] text-white/40">{r.growth_pct == null ? "new" : `${r.growth_pct}%`}</span></span> },
        ]} />
      {data && <p className="mt-3 text-xs text-white/40">Weights: {Object.entries(data.weights).map(([k, v]) => `${k} ${Math.round(v * 100)}%`).join(", ")}. Sample weights until JB Elite confirms its criteria.</p>}
    </Card>
  );
}

export default function Scorecards() {
  const { can } = useAuth();
  const { data, error, loading } = useApi("/purchasing/scorecards");
  const flags = useApi("/purchasing/supplier-flags", { status: "open" });
  const lead = useApi("/purchasing/lead-times");
  const late = Object.fromEntries((lead.data?.items || []).map((r) => [r.supplier_code, r.avg_days_late]));
  const [resolving, setResolving] = useState(null);
  return (
    <>
      <PageHeader title="Scorecards" sub="Supplier delivery, pricing and support scores, delay buffers added to customer ETAs, and recurring problems." />
      <Alert>{error}</Alert>
      {flags.data?.items?.length > 0 && (
        <Card title="Open supplier flags" className="mb-5">
          <ul className="space-y-2" data-testid="supplier-flags">
            {flags.data.items.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span><Badge tone={f.kind === "defective" ? "red" : "amber"}>{f.kind === "defective" ? "Defective deliveries" : "Late deliveries"}</Badge>{" "}
                  <span className="font-semibold">{f.supplier_name}</span> <span className="text-white/60">{f.text}</span></span>
                {can("purchasing", "approve") && <Button variant="ghost" onClick={() => setResolving(f)}>Resolve</Button>}
              </li>
            ))}
          </ul>
        </Card>
      )}
      <DataTable rows={data?.items?.map((r) => ({ ...r, id: r.supplier_code }))} loading={loading} empty="No suppliers yet."
        columns={[
          { key: "name", label: "Supplier", render: (r) => <span><Link className="text-jb-soft hover:underline" to={`/purchasing/suppliers/${r.supplier_code}`}>{r.name}</Link><span className="block text-xs text-white/40">{r.supplier_code} · {r.country}</span></span> },
          { key: "score", label: "Score", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums font-semibold">{score(r.score)}</span> },
          { key: "band", label: "Band", render: (r) => r.band && <Badge tone={BAND[r.band]}>{r.band}</Badge> },
          { key: "lead", label: "Lead time", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{r.standard_lead_days ? `${r.standard_lead_days} days` : "-"}<span className="block text-[11px] text-white/40">{late[r.supplier_code] == null ? "no deliveries" : `${late[r.supplier_code]} days late avg`}</span></span> },
          { key: "delivery", label: "Delivery", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{score(r.delivery)}<span className="block text-[11px] text-white/40">{r.deliveries} lines, 12m</span></span> },
          { key: "pricing", label: "Pricing", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{score(r.pricing)}<span className="block text-[11px] text-white/40">{r.price_index == null ? "no data" : `${r.price_index}% of standard`}</span></span> },
          { key: "support", label: "Support", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{score(r.support)}<span className="block text-[11px] text-white/40">{r.open_flags} open flag(s)</span></span> },
          { key: "buffer", label: "ETA buffer", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="tabular-nums">{r.buffer_days ? <Badge tone="amber">+{r.buffer_days} {r.buffer_days === 1 ? "day" : "days"}</Badge> : "none"}<span className="block text-[11px] text-white/40">from {r.buffer_samples} deliveries</span></span> },
        ]} />
      {data && (
        <p className="mt-3 text-xs text-white/40">
          Weights: {Object.entries(data.weights).map(([k, v]) => `${k} ${Math.round(v * 100)}%`).join(", ")}. {data.method.delivery}. {data.method.pricing}. {data.method.support}.
          The ETA buffer is added to customer delivery estimates for orders waiting on that supplier. Sample thresholds until JB Elite confirms its criteria.
        </p>
      )}
      {can("intel") && <CustomerScorecards />}
      {resolving && <Resolve flag={resolving} onOpenChange={(o) => !o && setResolving(null)} onDone={flags.reload} />}
    </>
  );
}
