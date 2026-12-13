import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status } from "@/components/biz";
import LinkedFilter, { useCompanyName } from "@/components/ui/LinkedFilter";

// SALES-22: what the rep does next with a quotation in this state
const NEXT = { draft: (x) => (x.needs_approval ? "Request approval" : "Send to customer"), rejected: () => "Edit and resubmit",
  pending_approval: () => "Waiting for the approver", approved: () => "Send to customer", sent: () => "Record the customer PO" };
const STATUS_OPTIONS = [{ value: "", label: "All statuses" }, { value: "open", label: "Open" }, { value: "draft,rejected", label: "Draft" },
  { value: "pending_approval", label: "Pending approval" }, { value: "approved", label: "Approved, not sent" }, { value: "sent", label: "Sent" },
  { value: "accepted", label: "Accepted" }, { value: "lost,expired", label: "Lost or expired" }];

export default function Quotations() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [sp, setSp] = useSearchParams();  // Command Deck links here with ?status= and ?company_id= (SVC-02, P21 D)
  // "Open" is the server's one definition (quotations.REPORT_OPEN, ?open=1), never a copied status list (P24, FLOW-11)
  const [status, setStatus] = useState(sp.get("open") === "1" ? "open" : sp.get("status") || "");
  const company = sp.get("company_id") || "";
  const coName = useCompanyName();
  const dq = useDebounced(q);
  const mine = sp.get("mine") === "1" ? 1 : undefined;  // ?mine=1 from the rep's first screen
  const { data, loading, error } = useApi("/quotations", { q: dq || undefined, ...(status === "open" ? { open: 1 } : { status: status || undefined }), mine, company_id: company || undefined });
  const linked = sp.toString() ? [STATUS_OPTIONS.find((o) => o.value === status)?.label || status, company && coName(company)] : [];
  return (
    <>
      <PageHeader title="Quotations" sub="Priced from the approved list with live stock and lead times."
        actions={can("sales", "create") && <Button onClick={() => nav("/sales/quotations/new")}><Plus size={15} /> New quotation</Button>} />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input aria-label="Search quotations" placeholder="Search number or customer" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="w-52" options={STATUS_OPTIONS} />
      </div>
      <LinkedFilter parts={linked} count={data?.total} noun="quotation" onClear={() => { setSp({}, { replace: true }); setStatus(""); }} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="quotations"
        onRowClick={(x) => nav(`/sales/quotations/${x.id}`)}
        columns={[
          { key: "number", label: "No.", className: "whitespace-nowrap font-mono text-xs" },
          { key: "customer_name", label: "Customer" },
          { key: "status", label: "Status", render: (x) => <span className="flex flex-wrap gap-1"><Status value={x.status} />{x.needs_approval && x.status === "draft" && <Badge tone="amber">approval not requested</Badge>}</span> },
          { key: "next", label: "Next step", render: (x) => <span className="whitespace-nowrap text-xs text-white/60">{NEXT[x.status]?.(x) || ""}</span> },
          { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (x) => fmtMoney(x.total_minor, x.currency) },
          { key: "lead", label: "Lead time", render: (x) => (x.lead_time_days ? <span className="whitespace-nowrap">{`${x.lead_time_days} days`}</span> : "ex-stock") },
          { key: "valid_until", label: "Valid until", render: (x) => <span className="whitespace-nowrap">{x.valid_until ? new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${String(x.valid_until).slice(0, 10)}T00:00:00Z`)) : "-"}</span> },
          { key: "created_at", label: "Created", render: (x) => <span className="whitespace-nowrap">{fmtDateTime(x.created_at)}</span> },
        ]} />
    </>
  );
}
