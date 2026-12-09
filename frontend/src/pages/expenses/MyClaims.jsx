import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { useApi } from "@/lib/useApi";
import { Alert, PageHeader, Select } from "@/components/ui";
import { Card } from "@/components/biz";
import { ClaimList, Figure, money } from "./common";
import { fmtDateTime } from "@/lib/format";
import { removeItem, retryItem, usePending, useSentRefresh } from "@/lib/offline";

const sum = (b) => Object.entries(b?.amounts || {}).map(([c, m]) => money(m, c)).join(" + ") || "0";

export default function MyClaims() {
  const [status, setStatus] = useState("");
  const { data, error, reload } = useApi("/expenses/claims", { scope: "mine", status: status || undefined });
  // P20: claims filed offline show here at once, with the time they were filed, until they are delivered
  const queued = usePending("expense_claim");
  useSentRefresh(["expense_claim", "expense_submit"], reload);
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
        {queued.length > 0 && (
          <ul className="mb-3 grid gap-2" data-testid="pending-claims">
            {queued.map((it) => (
              <li key={it.id} className="rounded-xl bg-white/[0.04] px-3 py-2.5 text-sm light:border light:border-black/10">
                <div className="flex items-center gap-3">
                  <span className="min-w-0 flex-1 truncate font-semibold text-white">{it.local?.merchant || "Expense claim"}</span>
                  <span className="shrink-0 tabular-nums text-white/80">{money(it.local?.amount_minor, it.local?.currency)}</span>
                </div>
                <p className="text-xs text-white/55">
                  Filed {fmtDateTime(it.captured_at)} ·{" "}
                  <span className={it.status === "failed" ? "text-red-300" : "text-amber-300"}>{it.status === "failed" ? "Not accepted" : "Waiting to send"}</span>
                </p>
                {it.status === "failed" && (
                  <p className="mt-1 text-xs text-red-300">{it.reason}{" "}
                    <button type="button" className="min-h-11 font-semibold underline" onClick={() => retryItem(it.id)}>Retry</button>{" "}
                    <button type="button" className="min-h-11 font-semibold underline" onClick={() => removeItem(it.id)}>Remove</button></p>
                )}
              </li>
            ))}
          </ul>
        )}
        <ClaimList items={data?.items} empty="No claims yet. Tap New claim and photograph a receipt." />
      </Card>
    </>
  );
}
