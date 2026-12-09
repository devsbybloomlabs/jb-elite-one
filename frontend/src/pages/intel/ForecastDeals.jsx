import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { fmtDate, plural } from "@/lib/format";
import { STAGE_WORDS, companyOptions, pct, php, today } from "./Forecast";

/** Probability of closing and predicted PO date per open deal, with the factors behind each (FCT-03, FCT-08). */

const WHEN = [{ value: "", label: "All open deals" }, { value: "month", label: "Closing this month" },
  { value: "quarter", label: "Closing this quarter" }, { value: "year", label: "Closing this year" }];

function Prob({ p }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-12 rounded-full bg-white/10" aria-hidden>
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
          {plural(data.total, "deal")} · {plural(data.closed_deals, "closed deal")} in the history
        </div>
      )}
      <DataTable rows={data?.items} loading={loading} empty="No open deals match."
        columns={[
          { key: "deal", label: "Deal", render: (d) => (
            <span className="block min-w-[8.5rem]"><span className="whitespace-nowrap">{d.number}</span><span className="block text-xs text-white/50">{d.title}</span></span>) },
          // the rep sits under the customer so the Why column fits a 1440 screen without sideways scrolling (PLAT-24)
          { key: "customer", label: "Customer", render: (d) => (
            <span className="block min-w-[8rem]"><Link className="text-jb-soft hover:underline" to={`/sales/customers/${d.customer.code}`}>{d.customer.name}</Link>
              <span className="block text-xs text-white/50">{d.rep?.name || "No rep"}</span></span>) },
          { key: "stage", label: "Stage", nowrap: true, render: (d) => <Badge tone="blue">{STAGE_WORDS[d.stage] || d.stage}</Badge> },
          { key: "p", label: "Probability", render: (d) => <Prob p={d.probability} /> },
          // the deal value sits under its expected value, one column fewer so Why fits beside it (PLAT-24)
          { key: "ev", label: "Expected value", className: "text-right", render: (d) => (
            <span className="block whitespace-nowrap tabular-nums"><span className="font-semibold text-jb-soft">{php(d.expected_value_minor)}</span>
              <span className="block text-xs text-white/50">of {php(d.value_minor)}</span></span>) },
          { key: "date", label: "Predicted PO", nowrap: true, render: (d) => fmtDate(d.predicted_po_date) },
          { key: "why", label: "Why", className: "min-w-[12rem] whitespace-normal", render: (d) => (!d.drivers.length ? "-" : (
            <details className="w-48 text-xs text-white/60" onClick={(e) => e.stopPropagation()}>
              <summary className="cursor-pointer list-none text-white/70 hover:text-white [&::-webkit-details-marker]:hidden"><span className="block">{d.drivers[0].label}</span>
                {d.drivers.length > 1 && <span className="block text-jb-soft">Show all {d.drivers.length} factors</span>}</summary>
              <ul className="mt-1 list-disc space-y-1 pl-4">{d.drivers.map((x, i) => <li key={i}>{x.label}</li>)}</ul>
            </details>)) },
        ]} />
    </>
  );
}
