import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status } from "@/components/biz";
import { CompanySelect, WaitingOn } from "./common";
import { fmtDay, fmtRange } from "../dayText";

const STATUS = [{ value: "pending", label: "Waiting for approval" }, { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" }, { value: "cancelled", label: "Cancelled" }, { value: "all", label: "All" }];

// FIN-24: the overtime kind in words (the same as the form)
const OT_KIND = { regular: "Regular day", rest_day: "Rest day", holiday: "Holiday" };

export default function Leave() {
  const [company, setCompany] = useState("");
  const [status, setStatus] = useState("pending");
  const params = { company_id: company || undefined, status };
  const lv = useApi("/hr/leave", params);
  const ot = useApi("/hr/overtime", params);
  const trail = {
    key: "act", label: "", className: "whitespace-nowrap text-right", render: (r) => (
      r.approval_id ? <Link className="inline-flex items-center text-xs text-jb-soft hover:underline max-sm:min-h-11" to={`/approvals/${r.approval_id}`}>Approval trail</Link> : null
    ),
  };
  return (
    <>
      <PageHeader title="Leave and overtime" sub="Filed by employees from self-service. The employee's department head decides first, then HR (a department head's own request goes to HR only); HR decides its step in the Sign-off Desk. The Waiting on column shows whose desk each request is on. Only the employee can withdraw a pending request. Approved leave marks attendance and approved overtime goes to payroll." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect all value={company} onChange={setCompany} />
        <Select label="Show" className="w-56" value={status} onChange={(e) => setStatus(e.target.value)} options={STATUS} />
      </div>
      <section className="mb-6"><h2 className="card-title mb-3">Leave requests</h2>
        <DataTable rows={lv.data?.items} loading={lv.loading} error={lv.error} exportDataset="leave_requests" empty="No leave requests."
          columns={[
            { key: "employee_name", label: "Employee", render: (r) => <><span className="text-white">{r.employee_name}</span><span className="block text-xs text-white/45">{r.number}</span></> },
            { key: "type_label", label: "Type", render: (r) => <>{r.type_label}{!r.paid && <span className="ml-1 text-xs text-amber-300">unpaid</span>}</> },
            { key: "dates", label: "Dates", render: (r) => fmtRange(r.start, r.end) },
            { key: "days", label: "Days", className: "whitespace-nowrap text-right tabular-nums" },
            { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
            { key: "waiting", label: "Waiting on", render: (r) => <WaitingOn r={r} /> },
            trail,
          ]} />
      </section>
      <section><h2 className="card-title mb-3">Overtime requests</h2>
        <DataTable rows={ot.data?.items} loading={ot.loading} error={ot.error} exportDataset="overtime_requests" empty="No overtime requests."
          columns={[
            { key: "employee_name", label: "Employee", render: (r) => <><span className="text-white">{r.employee_name}</span><span className="block text-xs text-white/45">{r.number}</span></> },
            { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) },
            { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums" },
            { key: "kind", label: "Day", render: (r) => OT_KIND[r.kind] || r.kind },
            { key: "reason", label: "Reason", render: (r) => <span className="line-clamp-2">{r.reason || "-"}</span> },
            { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
            { key: "waiting", label: "Waiting on", render: (r) => <WaitingOn r={r} /> },
            trail,
          ]} />
      </section>
    </>
  );
}
