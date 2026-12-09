import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Input, PageHeader, Select } from "@/components/ui";
import { Status } from "@/components/biz";
import DataTable from "@/components/ui/DataTable";
import { companyOptions, pct, php, today } from "./Forecast";

/** Probability of closing and predicted PO date per open deal, with the factors behind each (FCT-03, FCT-08). */

const WHEN = [{ value: "", label: "All open deals" }, { value: "month", label: "Closing this month" },
  { value: "quarter", label: "Closing this quarter" }, { value: "year", label: "Closing this year" }];

function Prob({ p }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-20 rounded-full bg-white/10" aria-hidden>
        <div className="h-2 rounded-full bg-jb" style={{ width: `${Math.round(p * 100)}%` }} />
      </div>
      <span className="tabular-nums">{pct(p)}</span>
    </div>
  );
}

export default function ForecastDeals() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const focus = params.get("opp");
  const [when, setWhen] = useState("");
  const [q, setQ] = useState("");
  const [companyId, setCompanyId] = useState("");
  const { data, error, loading } = useApi("/intel/forecast/opportunities", {
    period: when || undefined, start: when ? today() : undefined, q: q || undefined, opp: focus || undefined,
    company_id: companyId || undefined,
  });
  return (
    <>
      <PageHeader title="Closing probability" sub="Each open deal's chance of closing and predicted PO date, with the factors behind it." />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Input label="Search deals" placeholder="Number, title or customer" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select label="Predicted PO" value={when} onChange={(e) => setWhen(e.target.value)} options={WHEN} />
        <Select label="Company" value={companyId} onChange={(e) => setCompanyId(e.target.value)} options={companyOptions(user)} />
      </div>
      {focus && (
        <Alert kind="info">
          Showing one deal. <button type="button" className="font-semibold underline" onClick={() => setParams({})}>Show all deals</button>
        </Alert>
      )}
      <Alert>{error}</Alert>
      {data && (
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-white/60">
          <Badge tone={data.method === "history" ? "green" : "blue"}>{data.method === "history" ? "History model" : "Weighted pipeline"}</Badge>
          {data.total} deal(s) · {data.closed_deals} closed deals in the history
        </div>
      )}
      <DataTable rows={data?.items} loading={loading} empty="No open deals match."
        columns={[
          { key: "deal", label: "Deal", render: (d) => (
            <span>{d.number}<span className="block text-xs text-white/50">{d.title}</span></span>) },
          { key: "customer", label: "Customer", render: (d) => <Link className="text-jb-soft hover:underline" to={`/sales/customers/${d.customer.code}`}>{d.customer.name}</Link> },
          { key: "rep", label: "Rep", render: (d) => d.rep?.name || "-" },
          { key: "stage", label: "Stage", render: (d) => <Status value={d.stage} /> },
          { key: "value", label: "Value", className: "text-right", render: (d) => <span className="tabular-nums">{php(d.value_minor)}</span> },
          { key: "p", label: "Probability", render: (d) => <Prob p={d.probability} /> },
          { key: "ev", label: "Expected value", className: "text-right", render: (d) => <span className="tabular-nums font-semibold text-jb-soft">{php(d.expected_value_minor)}</span> },
          { key: "date", label: "Predicted PO", render: (d) => d.predicted_po_date },
          { key: "why", label: "Why", className: "min-w-[220px]", render: (d) => (!d.drivers.length ? "-" : (
            <details className="max-w-xs text-xs text-white/60" onClick={(e) => e.stopPropagation()}>
              <summary className="cursor-pointer list-none text-white/70 hover:text-white"><span className="line-clamp-1">{d.drivers[0].label}</span>
                {d.drivers.length > 1 && <span className="text-jb-soft">Show all {d.drivers.length} factors</span>}</summary>
              <ul className="mt-1 list-disc space-y-1 pl-4">{d.drivers.map((x, i) => <li key={i}>{x.label}</li>)}</ul>
            </details>)) },
        ]} />
    </>
  );
}
