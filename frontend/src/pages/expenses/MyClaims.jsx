import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { useApi } from "@/lib/useApi";
import { Alert, PageHeader, Select } from "@/components/ui";
import { Card } from "@/components/biz";
import { ClaimList, Figure, money } from "./common";

const sum = (b) => Object.entries(b?.amounts || {}).map(([c, m]) => money(m, c)).join(" + ") || "0";

export default function MyClaims() {
  const [status, setStatus] = useState("");
  const { data, error } = useApi("/expenses/claims", { scope: "mine", status: status || undefined });
  const { data: s } = useApi("/expenses/summary");
  const m = s?.mine || {};
  const waiting = { amounts: {} };
  ["approved", "in_payroll"].forEach((k) => Object.entries(m[k]?.amounts || {}).forEach(([c, v]) => { waiting.amounts[c] = (waiting.amounts[c] || 0) + v; }));
  return (
    <>
      <PageHeader title="My claims" sub="Photograph a receipt, the AI reads and checks it, and approved claims are paid with your next payroll."
        actions={<Link to="/expenses/new" className="inline-flex items-center gap-1.5 rounded-xl bg-jb px-4 py-2 text-sm font-semibold text-black hover:bg-jb-soft"><Plus size={16} /> New claim</Link>} />
      <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:grid-cols-3">
        <Figure value={m.submitted?.count || 0} name="Waiting for approval" tone={m.submitted?.count ? "amber" : undefined} />
        <Figure value={sum(waiting)} name="Approved, to be paid in payroll" />
        <Figure value={m.draft?.count || 0} name="Drafts" />
      </section>
      {error && <Alert>{error}</Alert>}
      <Card title="Claims" actions={
        <Select aria-label="Status" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "", label: "All" }, { value: "draft", label: "Drafts" }, { value: "submitted", label: "Waiting" },
            { value: "approved,in_payroll", label: "Approved" }, { value: "reimbursed", label: "Reimbursed" }, { value: "rejected", label: "Rejected" }]} />}>
        <ClaimList items={data?.items} empty="No claims yet. Tap New claim and photograph a receipt." />
      </Card>
    </>
  );
}
