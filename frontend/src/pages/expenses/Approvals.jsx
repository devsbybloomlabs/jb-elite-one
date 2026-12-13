import { useState } from "react";
import { Link } from "react-router-dom";
import { Check, X } from "lucide-react";
import { useApi } from "@/lib/useApi";
import { useLive } from "@/lib/live";
import { usePullToRefresh } from "@/lib/pullToRefresh";
import { Alert, Badge, Input, PageHeader } from "@/components/ui";
import SwipeRow, { SWIPE_COLORS } from "@/components/ui/SwipeRow";
import { usePhone } from "@/components/feed/phone";
import { Card, FormDialog } from "@/components/biz";
import { ClaimList, money, useCategories, useRoles } from "./common";
import { DecideButtons, useDecision } from "./ClaimDetail";
import { SkeletonRows } from "@/components/ui/Skeleton";

function Item({ it, onDone, onPending, catLabel, first }) {
  const d = it.doc;
  const claim = it.kind === "expense";
  const to = claim ? `/expenses/claims/${d.id}` : `/expenses/advances/${d.id}`;
  const phone = usePhone();
  const label = claim ? "claim" : "advance";
  const { can, decide } = useDecision(it.approval, { onDone, onPending, label });
  const [rejecting, setRejecting] = useState(false);
  const [why, setWhy] = useState("");
  const swipe = phone && can;  // P18A: right approves, left rejects (and asks why)
  return (
    <SwipeRow enabled={swipe} hint={swipe && first} className="-mx-5 first:-mt-4 last:-mb-4" innerClassName="px-5 py-4" data-testid="approval-item"
      right={{ label: "Approve", Icon: Check, color: SWIPE_COLORS.approve, onCommit: () => decide(true) }}
      left={{ label: "Reject", Icon: X, color: SWIPE_COLORS.reject, collapse: false, onCommit: () => { setWhy(""); setRejecting(true); } }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Link to={to} className="min-w-0 flex-1 hover:underline">
          <p className="truncate font-semibold text-white">{claim ? `${d.merchant || "Claim"} · ${catLabel(d.category)}` : `Cash advance: ${d.purpose}`}</p>
          <p className="text-xs text-white/50">{d.number} · {d.employee?.name}{d.department ? `, ${d.department}` : ""} · {d.company_id}</p>
        </Link>
        <p className="shrink-0 text-xl font-bold tabular-nums text-white">{money(claim ? d.original?.amount_minor : d.amount_minor, claim ? d.original?.currency : d.currency)}</p>
      </div>
      {claim && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {d.ai?.status === "unsure" && !d.ai?.verified_by ? <Badge tone="amber">AI unsure: {d.ai.checks?.map((c) => c.code.replace(/_/g, " ")).join(", ") || "low confidence"}</Badge> : <Badge tone="green">receipt OK</Badge>}
          {d.budget?.over ? <Badge tone="red">over budget: {d.budget.over_on.join(", ")}</Badge> : d.budget && <Badge tone="neutral">within budget</Badge>}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2"><DecideButtons approval={it.approval} onDone={onDone} onPending={onPending} label={label} /></div>
      <FormDialog open={rejecting} onOpenChange={setRejecting} title={`Reject this ${label}`} submitLabel="Reject" submitDisabled={why.trim().length < 3}
        description="The person sees your reason, so say what to change."
        onSubmit={() => { setRejecting(false); decide(false, why.trim()); }}>
        <Input label="Reason" required autoFocus value={why} onChange={(e) => setWhy(e.target.value)} />
      </FormDialog>
    </SwipeRow>
  );
}

export default function Approvals() {
  const { data, error, reload } = useApi("/expenses/approvals");
  const { seesAll } = useRoles();
  const cats = useCategories();
  const team = useApi("/expenses/claims", { scope: seesAll ? "all" : "team", limit: 50 });
  usePullToRefresh(() => Promise.all([reload(), team.reload()]));  // P18A
  useLive(["approval", "resync"], () => { reload(); team.reload(); });
  const [hidden, setHidden] = useState(() => new Set());
  const hide = (id, on) => setHidden((s) => { const n = new Set(s); if (on) n.add(id); else n.delete(id); return n; });
  const items = data?.items?.filter((it) => !hidden.has(it.approval.id));
  // the Sign-off Desk counts every approval waiting on this person; the claims and advances here are only part of it
  const desk = useApi("/approvals/inbox");
  const other = (desk.data?.items || []).filter((a) => !["expense", "cash_advance"].includes(a.doc_type)).length;
  return (
    <>
      <PageHeader title="Approvals and team" sub="Claims and cash advances waiting on you, with the AI check and the budget position." />
      {error && <Alert>{error}</Alert>}
      <Card title={`Waiting on you${items ? ` (${items.length})` : ""}`} className="mb-5">
        {items?.length ? (
          <ul className="divide-y divide-white/[0.06]">{items.map((it, i) => <Item key={it.approval.id} first={i === 0} it={it} catLabel={cats.label} onPending={(on) => hide(it.approval.id, on)} onDone={() => { reload(); team.reload(); }} />)}</ul>
        ) : (data ? <p className="text-sm text-white/50">No claims or advances waiting on you.</p> : <SkeletonRows rows={3} />)}
        {other > 0 && <p className="mt-3 text-sm text-white/60">{other} other {other === 1 ? "item" : "items"} waiting on you are not expenses. <Link to="/approvals" className="text-jb-soft hover:underline">Open the Sign-off Desk</Link></p>}
      </Card>
      <Card title={seesAll ? "Recent claims" : "Team claims"}>
        <ClaimList items={team.data?.items} showWho empty={seesAll ? "No claims yet." : "No claims from your team yet."} />
      </Card>
    </>
  );
}
