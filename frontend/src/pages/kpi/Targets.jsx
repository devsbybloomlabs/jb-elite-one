import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, label as human } from "@/components/biz";
import { cn } from "@/lib/utils";
import { Figure, Filters, Loading, Meter, compact, metricLabel, pct, php, useFilters } from "./common";

function GroupTable({ title, rows }) {
  return (
    <section className="min-w-0">
      <h2 className="mb-2 text-lg font-semibold">{title}</h2>
      <DataTable rowKey="label" rows={rows} empty="No sales targets in view."
        columns={[
          { key: "label", label: title.replace("By ", "").replace(/^./, (c) => c.toUpperCase()), render: (g) => <span className="font-medium text-white">{g.label}</span> },
          { key: "reps", label: "Reps", className: "text-right" },
          { key: "t", label: "Target", className: "text-right", render: (g) => compact(g.target_php_minor) },
          { key: "a", label: "Actual", className: "text-right", render: (g) => compact(g.po_php_minor) },
          { key: "p", label: "Attainment", className: "text-right", render: (g) => pct(g.attainment_pct) },
        ]} />
    </section>
  );
}

/** KPI-02 targets against actuals per rep, department and company, plus the non-sales KPI targets. */
export default function Targets() {
  const { params } = useFilters();
  const { data, error } = useApi("/kpi/targets", params);
  return (
    <>
      <PageHeader title="Targets against actuals" sub="Sales targets (rule sales_targets) against PO value, and each person's KPI targets (rule kpi_targets). Both PLACEHOLDER until the rulebook." />
      <Filters />
      <Loading data={data} error={error} />
      {data && (
        <div className="space-y-6">
          <section className="card p-6">
            <div className="grid grid-cols-2 gap-6 lg:grid-cols-3">
              <Figure label="Sales target" value={compact(data.totals.target_php_minor)} title={php(data.totals.target_php_minor)} />
              <Figure label="Actual PO value" value={compact(data.totals.po_php_minor)} title={php(data.totals.po_php_minor)} tone="blue" />
              <Figure label="Attainment" value={pct(data.totals.attainment_pct)} tone={data.totals.attainment_pct >= 100 ? "green" : undefined} />
            </div>
            {data.totals.target_php_minor > 0 && <Meter value={data.totals.attainment_pct} className="mt-5" />}
          </section>
          <section>
            <h2 className="mb-2 text-lg font-semibold">By rep</h2>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {data.reps.map((r) => (
                <Link key={r.key} to={`/kpi/people/${r.key}`} className="card block p-4 hover:bg-white/[0.03]">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="min-w-0 truncate font-semibold text-white">{r.label}</p>
                    <p className={cn("shrink-0 text-xl font-bold tabular-nums", r.attainment_pct >= 100 ? "text-emerald-300" : "text-white")}>{pct(r.attainment_pct)}</p>
                  </div>
                  <Meter value={r.attainment_pct} className="my-3" />
                  <p className="text-xs text-white/55">{compact(r.po_php_minor)} of {compact(r.target_php_minor)} · worked {compact(r.worked_php_minor)}, windfall {compact(r.windfall_php_minor)}</p>
                </Link>
              ))}
              {data.reps.length === 0 && <p className="text-sm text-white/55">No sales reps in view.</p>}
            </div>
          </section>
          <div className="grid gap-6 lg:grid-cols-2">
            <GroupTable title="By department" rows={data.departments} />
            <GroupTable title="By company" rows={data.companies} />
          </div>
          <Card title="KPI targets per person">
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="KPI targets per person">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead>
                  <tr className="border-b border-white/[0.06] text-xs uppercase tracking-wide text-white/40">
                    <th className="px-3 py-2 font-semibold">Person</th><th className="px-3 py-2 font-semibold">Measures</th>
                    <th className="px-3 py-2 text-right font-semibold">Met</th>
                  </tr>
                </thead>
                <tbody>
                  {data.kpis.map((k) => (
                    <tr key={k.id} className="border-b border-white/[0.04] last:border-0 align-top">
                      <td className="px-3 py-2.5"><Link to={`/kpi/people/${k.id}`} className="font-medium text-white hover:underline">{k.name}</Link>
                        <p className="text-xs text-white/45">{k.department} · {human(k.group)}</p></td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap gap-1.5">
                          {k.checks.map((c) => (
                            <span key={c.metric} className={cn("rounded-full px-2 py-0.5 text-xs",
                              c.met === true ? "bg-emerald-500/15 text-emerald-300" : c.met === false ? "bg-amber-400/15 text-amber-300" : "bg-white/5 text-white/40")}>
                              {metricLabel(c.metric)} {c.actual == null ? "no data" : c.actual}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{pct(k.score_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
