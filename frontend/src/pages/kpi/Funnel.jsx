import { useState } from "react";
import { useApi } from "@/lib/useApi";
import { PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Filters, Loading, compact, num, pct, php, useFilters } from "./common";

const STEP = [["visits", "rfqs", "visit_to_rfq_pct"], ["rfqs", "quotes", "rfq_to_quote_pct"], ["quotes", "pos", "quote_to_po_pct"]];

const STEP_TEXT = ["of visits raised a request", "of requests were quoted", "of quoted requests became a PO"];

/** KPI-03 visits -> RFQs -> quotations -> POs -> revenue -> gross profit, with conversion rates. */
export default function Funnel() {
  const { params } = useFilters();
  const [by, setBy] = useState("rep");
  const { data, error, loading } = useApi("/kpi/funnel", { ...params, by });
  const t = data?.total;
  const counts = data ? data.stages.filter((s) => !s.money) : [];
  const maxCount = Math.max(1, ...counts.map((s) => s.value));
  return (
    <>
      <PageHeader title="Sales funnel" sub="Field work through to gross profit for the period, with the conversion at each step." />
      <Filters />
      <Loading data={data} error={error} />
      {data && (
        <div className="space-y-6">
          <section className="card p-6" aria-label="Funnel">
            <ol className="space-y-3">
              {counts.map((s, i) => (
                <li key={s.key} className="grid grid-cols-[88px_1fr] items-center gap-3 sm:grid-cols-[120px_1fr_110px]">
                  <span className="text-sm text-white/70">{s.label}</span>
                  <div className="h-9 rounded-lg bg-white/[0.04]">
                    <div className="flex h-full items-center rounded-lg bg-jb/80 px-3 text-sm font-bold tabular-nums text-black"
                      style={{ width: `${Math.max(8, (100 * s.value) / maxCount)}%` }}>{num(s.value)}</div>
                  </div>
                  <span className="col-start-2 text-xs text-white/50 sm:col-start-auto sm:text-right">
                    {i < STEP.length ? <span title={data.definitions?.[STEP[i][2]]}>{pct(t.conversion[STEP[i][2]])} {STEP_TEXT[i]}</span> : ""}
                  </span>
                </li>
              ))}
            </ol>
            <div className="mt-6 grid grid-cols-2 gap-6 border-t border-white/[0.06] pt-5 sm:grid-cols-4">
              <div><p className="text-2xl font-bold tabular-nums" title={php(t.po_php_minor)}>{compact(t.po_php_minor)}</p><p className="text-sm text-white/65">PO value</p></div>
              <div><p className="text-2xl font-bold tabular-nums" title={php(t.revenue_php_minor)}>{compact(t.revenue_php_minor)}</p><p className="text-sm text-white/65">Revenue invoiced</p></div>
              <div><p className="text-2xl font-bold tabular-nums text-jb-soft" title={php(t.gp_php_minor)}>{compact(t.gp_php_minor)}</p><p className="text-sm text-white/65">Gross profit</p></div>
              <div><p className="text-2xl font-bold tabular-nums">{pct(t.gp_margin_pct)}</p><p className="text-sm text-white/65">GP margin</p></div>
            </div>
            <p className="mt-4 text-xs text-white/45">{data.basis}</p>
          </section>
          <section>
            <div className="mb-2 flex flex-wrap items-end justify-between gap-3">
              <h2 className="text-lg font-semibold">Breakdown</h2>
              <Select label="Group by" className="w-44" value={by} onChange={(e) => setBy(e.target.value)}
                options={[{ value: "rep", label: "Rep" }, { value: "department", label: "Department" }, { value: "company", label: "Company" }]} />
            </div>
            <DataTable rowKey="key" rows={data.rows} loading={loading} empty="Nothing in this period."
              columns={[
                { key: "label", label: by === "rep" ? "Rep" : by === "department" ? "Department" : "Company", render: (r) => <span className="font-medium text-white">{r.label || "Unassigned"}</span> },
                { key: "visits", label: "Visits", className: "text-right" },
                { key: "rfqs", label: "RFQs", className: "text-right" },
                { key: "quotes", label: "Quotes", className: "text-right" },
                { key: "pos", label: "POs", className: "text-right" },
                { key: "win", label: "Win rate", className: "text-right", render: (r) => pct(r.quote_win_rate_pct) },
                { key: "rev", label: "Revenue", className: "text-right", render: (r) => compact(r.revenue_php_minor) },
                { key: "gp", label: "Gross profit", className: "text-right", render: (r) => compact(r.gp_php_minor) },
                { key: "m", label: "Margin", className: "text-right", render: (r) => pct(r.gp_margin_pct) },
              ]} />
          </section>
        </div>
      )}
    </>
  );
}
