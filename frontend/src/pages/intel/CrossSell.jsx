import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { useAction } from "@/components/biz";
import DataTable from "@/components/ui/DataTable";
import { STAGE_WORDS, companyOptions, php } from "./Forecast";

/** Cross-sell candidates from installed equipment, purchase history and contracts (FCT-06). */

const TYPES = [["", "All"], ["replacement", "Replacement"], ["kit", "Conversion kits"], ["spares", "Spare parts"], ["contract", "Service contracts"]];
const TYPE_LABEL = Object.fromEntries(TYPES.slice(1));

export default function CrossSell() {
  const { user, can } = useAuth();
  const [params, setParams] = useSearchParams();
  const focus = params.get("key");
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const [companyId, setCompanyId] = useState("");
  const { data, error, loading, reload } = useApi("/intel/cross-sell", {
    type: type || undefined, q: q || undefined, company_id: companyId || undefined, key: focus || undefined,
  });
  const [run, busy] = useAction();
  const create = (c) => run(c.key, async () => (await api.post(`/intel/cross-sell/${encodeURIComponent(c.key)}/opportunity`)).data,
    (r) => (r.created ? `Opportunity ${r.opportunity.number} created` : `Already in the pipeline as ${r.opportunity.number}`)).then((r) => r && reload());
  return (
    <>
      <PageHeader title="Cross-sell" sub="Replacement, conversion kit, spare parts and service contract opportunities in your accounts." />
      <div className="mb-3 flex flex-wrap gap-1" role="group" aria-label="Filter by type">
        {TYPES.map(([k, l]) => (
          <Button key={l} variant={type === k ? "primary" : "ghost"} onClick={() => setType(k)}>
            {l}{k && data?.counts ? ` (${data.counts[k]})` : ""}
          </Button>
        ))}
      </div>
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Input label="Search" placeholder="Customer or reason" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select label="Company" value={companyId} onChange={(e) => setCompanyId(e.target.value)} options={companyOptions(user)} />
      </div>
      {focus && (
        <Alert kind="info">
          Showing one candidate. <button type="button" className="font-semibold underline" onClick={() => setParams({})}>Show all</button>
        </Alert>
      )}
      <Alert>{error}</Alert>
      <DataTable rows={data?.items?.map((c) => ({ ...c, id: c.key }))} loading={loading} empty="No cross-sell candidates match."
        columns={[
          { key: "customer", label: "Customer", render: (c) => <Link className="text-jb-soft hover:underline" to={`/sales/customers/${c.customer_code}`}>{c.customer_name}</Link> },
          { key: "type", label: "Type", render: (c) => <Badge tone="blue">{TYPE_LABEL[c.type] || c.type}</Badge> },
          { key: "reason", label: "Why", render: (c) => <span className="text-sm text-white/70">{c.reason}</span> },
          { key: "value", label: "Est. value", className: "text-right", render: (c) => <span className="tabular-nums">{php(c.est_value_minor)}</span> },
          { key: "rep", label: "Account owner", render: (c) => c.rep?.name || "-" },
          { key: "act", label: "", render: (c) => (c.opportunity
            ? <span className="flex items-center gap-1 text-xs"><Badge tone="blue">{STAGE_WORDS[c.opportunity.stage] || c.opportunity.stage}</Badge> <Link className="text-jb-soft hover:underline" to={`/intel/deals?opp=${c.opportunity.id}`}>{c.opportunity.number}</Link></span>
            : can("intel", "create") && <Button variant="ghost" busy={busy === c.key} onClick={() => create(c)}>Create opportunity</Button>) },
        ]} />
      {data && <p className="mt-3 text-xs text-white/40">Replacement within {data.policy.replacement_within_days} days; spares gap {data.policy.spares_gap_days} days. Values are list-price estimates and placeholders until JB Elite's rules are confirmed.</p>}
    </>
  );
}
