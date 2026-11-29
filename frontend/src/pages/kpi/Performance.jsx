import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Figure, Filters, Loading, Spark, pct, useFilters } from "./common";

/** KPI-06 engineer response and resolution, attendance and task completion per person, with a six-month trend. */
export default function Performance() {
  const nav = useNavigate();
  const { params } = useFilters();
  const [group, setGroup] = useState("");
  const { data, error, loading } = useApi("/kpi/performance", { ...params, group: group || undefined });
  const e = data?.engineers;
  const p = data?.people;
  return (
    <>
      <PageHeader title="Performance" sub="Engineers' response and resolution times, and everyone's attendance and task completion, against the KPI targets." />
      <Filters />
      <Loading data={data} error={error} />
      {data && (
        <div className="space-y-5">
          <section className="card grid grid-cols-2 gap-6 p-6 lg:grid-cols-4">
            <Figure label="Tickets handled" value={e.tickets} note={`${e.resolved} resolved by ${e.engineers} engineers`} />
            <Figure label="Avg first response" value={e.response_minutes == null ? "-" : `${Math.round(e.response_minutes)} min`} />
            <Figure label="Avg resolution" value={e.resolution_hours == null ? "-" : `${e.resolution_hours} h`} />
            <Figure label="Attendance" value={pct(p.attendance_rate_pct)} note={`Tasks done ${pct(p.task_completion_pct)}`} />
          </section>
          <div className="flex flex-wrap items-end gap-3">
            <Select label="Show" className="w-48" value={group} onChange={(ev) => setGroup(ev.target.value)}
              options={[{ value: "", label: "Everyone" }, { value: "service", label: "Engineers" }, { value: "sales", label: "Sales" }, { value: "staff", label: "Other staff" }]} />
          </div>
          <DataTable rows={data.items} loading={loading} onRowClick={(r) => nav(`/kpi/people/${r.id}`)} empty="No people in view."
            columns={[
              { key: "name", label: "Name", render: (r) => <div><p className="font-medium text-white">{r.name}</p><p className="text-xs text-white/45">{r.department}</p></div> },
              { key: "tickets", label: "Tickets", className: "text-right", render: (r) => (r.engineer ? r.engineer.tickets : "") },
              { key: "resp", label: "Response", className: "text-right", render: (r) => (r.engineer?.response_minutes != null ? `${Math.round(r.engineer.response_minutes)}m` : "") },
              { key: "res", label: "Resolution", className: "text-right", render: (r) => (r.engineer?.resolution_hours != null ? `${r.engineer.resolution_hours}h` : "") },
              { key: "att", label: "Attendance", className: "text-right", render: (r) => pct(r.attendance?.attendance_rate_pct) },
              { key: "late", label: "Late", className: "text-right", render: (r) => (r.attendance ? r.attendance.late_count : "-") },
              { key: "tasks", label: "Tasks done", className: "text-right", render: (r) => pct(r.tasks?.task_completion_pct) },
              { key: "trend", label: "6 months", render: (r) => (r.engineer
                ? <Spark label="Response minutes" points={r.trend.map((t) => ({ m: t.month, v: t.response_minutes }))} suffix=" min" />
                : <Spark label="Attendance" points={r.trend.map((t) => ({ m: t.month, v: t.attendance_rate_pct ?? t.task_completion_pct }))} suffix="%" />) },
              { key: "score", label: "Targets met", className: "text-right", render: (r) => pct(r.score_pct) },
            ]} />
        </div>
      )}
    </>
  );
}
