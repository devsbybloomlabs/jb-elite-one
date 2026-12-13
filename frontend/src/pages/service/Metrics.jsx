import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Input, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card } from "@/components/biz";
import CompanySelect from "@/components/CompanySelect";
import { Stat, Stats, fmtMinutes, isoDay, num, pct } from "./common";
import { plural } from "@/lib/format";

const hours = (h) => (h == null ? "-" : `${num(h)} h`);

/** SVC-07: response, resolution and repair times, first-time fix, repeat failures and SLA results. */
export default function Metrics() {
  const { can } = useAuth();
  const [from, setFrom] = useState(() => isoDay(new Date(Date.now() - 89 * 86400000)));
  const [to, setTo] = useState(() => isoDay(new Date()));
  const [company, setCompany] = useState("");
  const { data, error, loading } = useApi("/service/metrics", { from, to, company_id: company || undefined });
  const s = data?.summary || {};
  const rows = data?.by_engineer?.map((r) => ({ ...r, id: r.user_id }));
  const repeats = data?.repeat_failures?.map((r) => ({ ...r, id: r.serial_no }));
  return (
    <>
      <PageHeader title="Repair KPIs" sub="How fast the team responds and fixes, per engineer, and which machines keep failing." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Input label="From" type="date" className="w-40" value={from} onChange={(e) => setFrom(e.target.value)} />
        <Input label="To" type="date" className="w-40" value={to} onChange={(e) => setTo(e.target.value)} />
        <CompanySelect all value={company} onChange={setCompany} />
      </div>
      <Alert>{error}</Alert>
      <Stats label="Service summary">
        <Stat label="Tickets" value={s.tickets ?? "-"} note={`${s.resolved ?? 0} resolved`} />
        <Stat label="Avg first response" value={fmtMinutes(s.response_minutes)} tone="blue" />
        <Stat label="Avg resolution" value={hours(s.resolution_hours)} note={`Repair time ${hours(s.repair_hours)}`} />
        <Stat label="First-time fix" value={pct(s.first_time_fix_pct)} tone={s.first_time_fix_pct != null && s.first_time_fix_pct < 70 ? "amber" : undefined} />
        <Stat label="SLA met" value={pct(s.sla_met_pct)} note={plural(s.sla_breaches ?? 0, "breach", "breaches")} tone={s.sla_breaches ? "red" : undefined} />
        <Stat label="Repeat failures" value={s.repeat_failures ?? "-"} tone={s.repeat_failures ? "amber" : undefined} />
      </Stats>
      <section aria-label="By engineer" className="mb-6">
        <h2 className="card-title mb-3">By engineer</h2>
        <DataTable rows={rows} loading={loading} exportDataset={can("service", "export") ? "service_reports" : undefined} empty="No service work in this period."
          columns={[
            { key: "name", label: "Engineer", render: (r) => <span className="text-white">{r.name}</span> },
            { key: "tickets", label: "Tickets", className: "text-right" },
            { key: "resolved", label: "Resolved", className: "text-right" },
            { key: "response_minutes", label: "Response", className: "text-right", render: (r) => fmtMinutes(r.response_minutes) },
            { key: "resolution_hours", label: "Resolution", className: "text-right", render: (r) => hours(r.resolution_hours) },
            { key: "repair_hours", label: "Repair", className: "text-right", render: (r) => hours(r.repair_hours) },
            { key: "first_time_fix_pct", label: "First-time fix", className: "text-right", render: (r) => pct(r.first_time_fix_pct) },
            { key: "jobs_completed", label: "Jobs done", className: "text-right" },
            { key: "jobs_per_day", label: "Jobs/day", className: "text-right", render: (r) => num(r.jobs_per_day, 2) },
          ]} />
      </section>
      <Card title="Repeat failures">
        {repeats && !repeats.length && <p className="text-sm text-white/55">No machine failed again soon after a fix in this period.</p>}
        <ul className="space-y-2 text-sm">
          {(repeats || []).map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-ink-900 p-3">
              <div className="min-w-0">
                <p className="font-semibold"><span className="font-mono text-xs text-white/70">{r.serial_no}</span> {r.model}</p>
                <p className="text-xs text-white/55">{r.customer_name} · tickets {(r.ticket_numbers || []).join(", ")}</p>
              </div>
              <span className="flex items-center gap-3">
                <span className="text-sm font-bold tabular-nums text-amber-300">{r.count === 1 ? "1 repeat" : `${r.count} repeats`}</span>
                <Link to={`/service/tickets?serial=${encodeURIComponent(r.serial_no)}`} className="text-xs text-jb-soft hover:underline">See tickets</Link>
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
