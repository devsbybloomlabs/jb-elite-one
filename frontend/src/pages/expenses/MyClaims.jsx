import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { useApi } from "@/lib/useApi";
import { Alert, PageHeader, Select } from "@/components/ui";
import { Card } from "@/components/biz";
import { ClaimList, Figure, money } from "./common";
import { fmtDateTime } from "@/lib/format";
import { removeItem, retryItem, useOnline, usePending, useSentRefresh } from "@/lib/offline";
import { OutboxChip } from "@/components/layout/OfflineBar";
import StarBorder from "@/components/ui/motion/StarBorder";

const sum = (b) => Object.entries(b?.amounts || {}).map(([c, m]) => money(m, c)).join(" + ") || "0";

export default function MyClaims() {
  const [status, setStatus] = useState("");
  const { data, error, reload } = useApi("/expenses/claims", { scope: "mine", status: status || undefined });
  // P20: claims filed offline show here at once, with the time they were filed, until they are delivered
  const queued = usePending("expense_claim");
  const online = useOnline();
  useSentRefresh(["expense_claim", "expense_submit"], reload);
  const { data: s } = useApi("/expenses/summary");
  const m = s?.mine || {};
  const waiting = { amounts: {} };
  ["approved", "in_payroll"].forEach((k) => Object.entries(m[k]?.amounts || {}).forEach(([c, v]) => { waiting.amounts[c] = (waiting.amounts[c] || 0) + v; }));
  return (
    <>
      <PageHeader title="My claims" sub="Photograph a receipt, the AI reads and checks it, and approved claims are paid with your next payroll."
        actions={(
          // no claims yet: a star of light runs round New claim, the one way in (Star Border)
          <StarBorder on={data && !status && !data.items?.length}>
            <Link to="/expenses/new" className="inline-flex items-center gap-1.5 rounded-xl bg-jb px-4 py-2 text-sm font-semibold text-black hover:bg-jb-soft"><Plus size={16} /> New claim</Link>
          </StarBorder>
        )} />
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
          <ul className="mb-3 grid grid-cols-1 gap-2" data-testid="pending-claims">
            {queued.map((it) => (
              <li key={it.id} className="min-w-0 rounded-xl bg-white/[0.04] px-3 py-2.5 text-sm light:border light:border-black/10">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                  <span className="min-w-0 break-words font-semibold text-white">{it.local?.merchant || "Expense claim"}</span>
                  <span className="tabular-nums text-white/80">{money(it.local?.amount_minor, it.local?.currency)}</span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-white/55">
                  <span>Filed {fmtDateTime(it.captured_at)}</span>
                  <OutboxChip item={it} />
                </div>
                {it.status === "failed" && (
                  <>
                    {it.reason && <p className="mt-1.5 break-words text-xs text-red-300">{it.reason}</p>}
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button type="button" disabled={!online} onClick={() => retryItem(it.id)}
                        className="h-11 rounded-xl bg-jb px-5 text-[14px] font-semibold text-black active:scale-[0.97] disabled:opacity-40">Try again</button>
                      <button type="button" onClick={() => removeItem(it.id)}
                        className="h-11 rounded-xl bg-white/[0.08] px-5 text-[14px] font-semibold text-white active:scale-[0.97]">Remove</button>
                    </div>
                  </>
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
