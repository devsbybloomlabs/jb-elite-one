import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status } from "@/components/biz";

export default function Quotations() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const dq = useDebounced(q);
  const { data, loading, error } = useApi("/quotations", { q: dq || undefined, status: status || undefined });
  return (
    <>
      <PageHeader title="Quotations" sub="Priced from the approved list with live stock and lead times."
        actions={can("sales", "create") && <Button onClick={() => nav("/sales/quotations/new")}><Plus size={15} /> New quotation</Button>} />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input aria-label="Search quotations" placeholder="Search number or customer" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="w-52"
          options={[{ value: "", label: "All statuses" }, { value: "draft,rejected", label: "Draft" }, { value: "pending_approval", label: "Waiting for approval" },
            { value: "approved", label: "Approved, not sent" }, { value: "sent", label: "Sent" }, { value: "accepted", label: "Accepted" },
            { value: "lost,expired", label: "Lost or expired" }]} />
      </div>
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="quotations"
        onRowClick={(x) => nav(`/sales/quotations/${x.id}`)}
        columns={[
          { key: "number", label: "No.", className: "font-mono text-xs" },
          { key: "customer_name", label: "Customer" },
          { key: "status", label: "Status", render: (x) => <span className="flex flex-wrap gap-1"><Status value={x.status} />{x.needs_approval && x.status === "draft" && <Badge tone="amber">needs approval</Badge>}</span> },
          { key: "total", label: "Total", className: "text-right", render: (x) => fmtMoney(x.total_minor, x.currency) },
          { key: "lead", label: "Lead time", render: (x) => (x.lead_time_days ? `${x.lead_time_days} days` : "ex-stock") },
          { key: "valid_until", label: "Valid until" },
          { key: "created_at", label: "Created", render: (x) => fmtDateTime(x.created_at) },
        ]} />
    </>
  );
}
