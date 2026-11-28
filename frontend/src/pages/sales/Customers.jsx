import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Input, PageHeader, Select, Button } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, useAction } from "@/components/biz";

const COMPANIES = ["JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"];

function NewCustomer({ open, onOpenChange, onDone }) {
  const { user } = useAuth();
  const own = (user?.company_ids || []).filter((c) => c !== "*");
  const [f, setF] = useState({ name: "", company_id: own[0] || "JBE-PH", country: "PH", industry: "", currency: "USD", payment_terms_days: 30 });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const r = await run("s", () => api.post("/customers", { ...f, payment_terms_days: +f.payment_terms_days }), "Customer added");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New customer" onSubmit={submit} busy={busy === "s"}>
      <Input label="Name" required value={f.name} onChange={set("name")} />
      <div className="grid grid-cols-2 gap-3">
        <Select label="JB Elite company" value={f.company_id} onChange={set("company_id")} options={own.length ? own : COMPANIES} />
        <Select label="Country" value={f.country} onChange={set("country")} options={["PH", "TH", "SG", "US", "MY", "VN", "CN", "TW", "JP", "KR", "OTHER"]} />
        <Input label="Industry" value={f.industry} onChange={set("industry")} />
        <Select label="Quote currency" value={f.currency} onChange={set("currency")} options={["PHP", "USD", "THB", "SGD"]} />
        <Input label="Payment terms (days)" type="number" value={f.payment_terms_days} onChange={set("payment_terms_days")} />
      </div>
    </FormDialog>
  );
}

export default function Customers() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const { data, loading, error } = useApi("/customers", { q: q || undefined, limit: 500 });
  const [open, setOpen] = useState(false);
  return (
    <>
      <PageHeader title="Customers" sub="Customers, contacts and decision-makers (SAL-01)."
        actions={can("sales", "create") && <Button onClick={() => setOpen(true)}><Plus size={15} /> New customer</Button>} />
      <Input aria-label="Search customers" placeholder="Search by name, code or industry" value={q} onChange={(e) => setQ(e.target.value)} className="mb-4 max-w-sm" />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="customers"
        onRowClick={(c) => nav(`/sales/customers/${c.code}`)}
        columns={[
          { key: "code", label: "Code", className: "font-mono text-xs" },
          { key: "name", label: "Customer" },
          { key: "industry", label: "Industry" },
          { key: "country", label: "Country" },
          { key: "company_id", label: "Company" },
          { key: "equipment_count", label: "Installed units", className: "text-right" },
          { key: "open_opportunities", label: "Open deals", className: "text-right" },
        ]} />
      <NewCustomer open={open} onOpenChange={setOpen} onDone={(c) => nav(`/sales/customers/${c.code}`)} />
    </>
  );
}
