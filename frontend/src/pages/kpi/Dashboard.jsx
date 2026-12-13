import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card } from "@/components/biz";
import ActivityCharts from "@/components/feed/ActivityCharts";
import { fmtMinutes } from "@/lib/clock";
import { Figure, Filters, Loading, Meter, compact, isThisMonth, pct, periodText, php, useFilters } from "./common";

/** KPI-01 company / department dashboard. */
export default function Dashboard() {
  const { params } = useFilters();
  const { data, error } = useApi("/kpi/dashboard", params);
  const s = data?.sales;
  return (
    <>
      <PageHeader title="KPI dashboard" sub="Sales, service and people measures for the companies and departments you look after. Money in PHP at today's BSP rate." />
      <Filters />
      <Loading data={data} error={error} />
      {data && (
        <div className="space-y-5">
          <p className="text-sm text-white/60" data-testid="kpi-period">Figures for {periodText(data.period.label)}{isThisMonth(data.period.label) ? " (the month so far)" : ""}.</p>
          <section className="card p-6" aria-label="Sales headline">
            <div className="grid grid-cols-2 gap-6 lg:grid-cols-4">
              <Figure label="PO value" value={compact(s.po_php_minor)} title={php(s.po_php_minor)} note={`${s.pos} POs`} tone="blue" />
              <Figure label="Revenue invoiced" value={compact(s.revenue_php_minor)} title={php(s.revenue_php_minor)} />
              <Figure label="Gross profit" value={compact(s.gp_php_minor)} title={php(s.gp_php_minor)} note={s.gp_margin_pct != null ? `${s.gp_margin_pct}% margin` : "Nothing invoiced"} />
              <Figure label="Sales target attainment" value={pct(s.attainment_pct)} note={s.target_php_minor ? `of ${compact(s.target_php_minor)}` : "No sales targets in view"}
                tone={s.attainment_pct >= 100 ? "green" : undefined} />
            </div>
            {s.target_php_minor > 0 && <Meter value={s.attainment_pct} className="mt-5" />}
          </section>
          <section className="card grid grid-cols-2 gap-6 p-6 lg:grid-cols-4" aria-label="Service and people">
            <Figure label="Service tickets" value={data.service.tickets} note={`opened in ${periodText(data.period.label)}, ${data.service.resolved} resolved`} />
            <Figure label="Avg first response" value={data.service.response_minutes == null ? "-" : fmtMinutes(data.service.response_minutes)}
              note={`${periodText(data.period.label)}${data.service.resolution_hours == null ? "" : `, ${data.service.resolution_hours} h to resolve`}`} />
            <Figure label="Attendance" value={pct(data.people.attendance_rate_pct)} note={data.people.has_attendance ? `${data.people.late_count} late arrivals` : "No time records yet"} />
            <Figure label="Tasks completed" value={data.people.tasks && data.people.task_completion_pct ? pct(data.people.task_completion_pct) : "-"}
              note={data.people.tasks ? (data.people.task_completion_pct ? `${data.people.tasks} tasks, ${data.people.people} people` : `none of ${data.people.tasks} tasks done yet`) : "no tasks in this period"} />
          </section>
          <div className="grid gap-5 2xl:grid-cols-[1.4fr_1fr]">
            <section className="min-w-0">
              <h2 className="mb-2 text-lg font-semibold">By department</h2>
              <DataTable rowKey="department" rows={data.departments} empty="No people in view."
                columns={[
                  { key: "department", label: "Department", render: (d) => <span className="font-medium text-white">{d.department}</span> },
                  { key: "people", label: "People", className: "text-right" },
                  { key: "po", label: "PO value", className: "text-right", render: (d) => (d.sales ? compact(d.sales.po_php_minor) : "") },
                  { key: "gp", label: "Gross profit", className: "text-right", render: (d) => (d.sales ? compact(d.sales.gp_php_minor) : "") },
                  { key: "tickets", label: "Tickets", className: "text-right", render: (d) => (d.service.engineers ? d.service.tickets : "") },
                  { key: "att", label: "Attendance", className: "text-right", render: (d) => pct(d.attendance_rate_pct) },
                  { key: "tasks", label: "Tasks done", className: "text-right", render: (d) => pct(d.task_completion_pct) },
                ]} />
            </section>
            <Card title="Top reps" className="min-w-0">
              {data.top_reps.length === 0 && <p className="text-sm text-white/55">No sales reps in view.</p>}
              <ul className="space-y-4">
                {data.top_reps.map((r) => (
                  <li key={r.key}>
                    <Link to={`/kpi/people/${r.key}`} className="flex items-baseline justify-between gap-3 hover:underline">
                      <span className="min-w-0 truncate font-medium text-white">{r.label}</span>
                      <span className="shrink-0 tabular-nums text-white/80">{compact(r.po_php_minor)} · {pct(r.attainment_pct)}</span>
                    </Link>
                    {r.target_php_minor ? <Meter value={r.attainment_pct} className="mt-2" /> : null}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
          <ActivityCharts />
        </div>
      )}
    </>
  );
}
