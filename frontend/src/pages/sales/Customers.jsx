import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useDebounced, usePagedApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Input, PageHeader, Select, Button } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, useAction } from "@/components/biz";
import { useMyCompanies } from "@/lib/companies";
import Avatar from "@/components/layout/Avatar";
import { usePhone } from "@/components/feed/phone";
import BatchPaste from "@/components/BatchPaste";

function NewCustomer({ open, onOpenChange, onDone }) {
  const own = useMyCompanies();
  const [f, setF] = useState({ name: "", company_id: own[0]?.value || "JBE-PH", country: "PH", industry: "", currency: "USD", payment_terms_days: 30 });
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
        <Select label="JB Elite company" value={f.company_id} onChange={set("company_id")} options={own} />
        <Select label="Country" value={f.country} onChange={set("country")} options={["PH", "TH", "SG", "US", "MY", "VN", "CN", "TW", "JP", "KR", "OTHER"]} />
        <Input label="Industry" value={f.industry} onChange={set("industry")} />
        <Select label="Quote currency" value={f.currency} onChange={set("currency")} options={["PHP", "USD", "THB", "SGD"]} />
        <Input label="Payment terms (days)" type="number" value={f.payment_terms_days} onChange={set("payment_terms_days")} />
      </div>
    </FormDialog>
  );
}

export default function Customers() {
  const [paste, setPaste] = useState(false);
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const { data, loading, error, pager } = usePagedApi("/customers", { q: dq || undefined });
  const [open, setOpen] = useState(false);
  const phone = usePhone();
  // SALES-14: on a phone a customer is its name, then industry and open deals; the code and the rest stay on the desktop table
  const hidden = phone ? new Set(["code", "country", "company_id", "account_owner", "equipment_count"]) : undefined;
  return (
    <>
      <PageHeader title="Customers" sub="Customers, contacts and decision-makers."
        actions={can("sales", "create") && <>
          <Button info="Paste from sheet" variant="ghost" onClick={() => setPaste(true)}>Paste from sheet</Button>
          <Button onClick={() => setOpen(true)}><Plus size={15} /> New customer</Button>
        </>} />
      <BatchPaste entity="customer" label="customers" columns="Name, Industry, Country, Payment terms (days), Currency, Address" open={paste} onOpenChange={setPaste} />
      <Input aria-label="Search customers" placeholder="Search by name, code or industry" value={q} onChange={(e) => setQ(e.target.value)} className="mb-4 max-w-sm" />
      <DataTable rows={data?.items} pager={pager} loading={loading} error={error} exportDataset="customers"
        onRowClick={(c) => nav(`/sales/customers/${c.code}`)}
        hidden={hidden}
        columns={[
          { key: "name", label: "Customer" },
          { key: "code", label: "Code", className: "whitespace-nowrap font-mono text-xs" },
          { key: "industry", label: "Industry" },
          { key: "country", label: "Country" },
          { key: "company_id", label: "Company" },
          { key: "account_owner", label: "Owner", render: (c) => c.account_owner
            ? <span className="inline-flex items-center gap-2"><Avatar user={c.account_owner} size={20} /><span className="truncate">{c.account_owner.name}</span></span> : "-" },
          { key: "equipment_count", label: "Installed units", className: "text-right tabular-nums" },
          { key: "open_opportunities", label: "Open deals", className: "text-right tabular-nums" },
        ]} />
      <NewCustomer open={open} onOpenChange={setOpen} onDone={(c) => nav(`/sales/customers/${c.code}`)} />
    </>
  );
}
