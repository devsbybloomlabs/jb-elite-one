import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, useAction } from "@/components/biz";

export function Invoices() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const { data, loading, error, reload } = useApi("/purchasing/invoices", { status: status || undefined });
  const [resolving, setResolving] = useState(null);
  const [reason, setReason] = useState("");
  const [run, busy] = useAction();
  const accept = async () => {
    if (await run("s", () => api.post(`/purchasing/invoices/${resolving.id}/accept-variance`, { reason }), "Variance accepted")) { setResolving(null); setReason(""); reload(); }
  };
  return (
    <>
      <PageHeader title="Supplier invoices" sub="Each invoice is matched against its PO and goods received; differences are flagged." />
      <Select aria-label="Match status" className="mb-4 w-52" value={status} onChange={(e) => setStatus(e.target.value)}
        options={[{ value: "", label: "All" }, { value: "discrepancy", label: "Flagged" }, { value: "matched", label: "Matched" }, { value: "accepted_with_variance", label: "Accepted with variance" }]} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="supplier_invoices"
        columns={[
          { key: "invoice_no", label: "Invoice" }, { key: "supplier_name", label: "Supplier" },
          { key: "po_number", label: "PO", render: (i) => <button type="button" className="text-jb-soft hover:underline" onClick={() => nav(`/purchasing/orders/${i.po_id}`)}>{i.po_number}</button> },
          { key: "status", label: "Match", render: (i) => <Status value={i.status} /> },
          { key: "issues", label: "Issues", render: (i) => i.match.issues.join("; ") },
          { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (i) => fmtMoney(i.total_minor, i.currency) },
          { key: "act", label: "", render: (i) => (i.status === "discrepancy" && can("purchasing", "approve") ? <Button variant="ghost" onClick={() => setResolving(i)}>Accept variance</Button> : "") },
        ]} />
      <FormDialog open={!!resolving} onOpenChange={(o) => !o && setResolving(null)} title="Accept invoice variance" busy={busy === "s"} onSubmit={accept}>
        <Input label="Reason" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Freight surcharge agreed by email" />
      </FormDialog>
    </>
  );
}
