import { useNavigate, useParams, Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useApi } from "@/lib/useApi";
import { PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { label as human } from "@/components/biz";
import { Filters, Loading, PersonKpis, compact, pct, useFilters } from "./common";

/** KPI-01 individual drill-down: everyone in view with their headline measures. */
export default function People() {
  const nav = useNavigate();
  const { params } = useFilters();
  const { data, error, loading } = useApi("/kpi/people", params);
  return (
    <>
      <PageHeader title="People" sub="Each person's measures for the period. Open a row for their full KPI card and six-month trend." />
      <Filters />
      <Loading data={data} error={error} />
      {data && (
        <DataTable rows={data.items} loading={loading} onRowClick={(p) => nav(`/kpi/people/${p.id}`)} empty="No people in view."
          columns={[
            { key: "name", label: "Name", className: "min-w-[11rem]", render: (p) => (
              <div className="min-w-0">
                <p className="font-medium text-white">{p.name}</p>
                <p className="text-xs text-white/45">{p.position || human(p.roles[0] || "")}</p>
              </div>) },
            { key: "department", label: "Department" },
            { key: "po", label: "PO value", className: "text-right", render: (p) => (p.sales ? compact(p.sales.po_php_minor) : "") },
            { key: "target", label: "Target", className: "text-right", render: (p) => (p.sales?.target_php_minor ? compact(p.sales.target_php_minor) : "") },
            { key: "att", label: "Attainment", className: "text-right", render: (p) => (p.sales?.attainment_pct != null ? pct(p.sales.attainment_pct) : "") },
            { key: "tickets", label: "Tickets", className: "text-right", render: (p) => (p.engineer ? p.engineer.tickets : "") },
            { key: "attendance", label: "Attendance", className: "text-right", render: (p) => pct(p.attendance?.attendance_rate_pct) },
            { key: "tasks", label: "Tasks done", className: "text-right", render: (p) => pct(p.tasks?.task_completion_pct) },
            { key: "score", label: "Targets met", className: "text-right", render: (p) => pct(p.score_pct) },
          ]} />
      )}
    </>
  );
}

export function PersonDetail() {
  const { id } = useParams();
  const { f } = useFilters();
  const { data, error } = useApi(`/kpi/people/${id}`, { period: f.period });
  const p = data?.person;
  return (
    <>
      <Link to="/kpi/people" className="mb-3 inline-flex items-center gap-1.5 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> People</Link>
      <PageHeader title={p?.name || "Person"} sub={p ? [p.position || human(p.roles[0] || ""), p.department, p.company_id].filter(Boolean).join(" · ") : null} />
      <Filters department={false} company={false} />
      <Loading data={data} error={error} />
      <PersonKpis data={data} commissionLink />
    </>
  );
}
