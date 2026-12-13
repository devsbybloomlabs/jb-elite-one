import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { deferWithUndo } from "@/lib/undo";
import FuseButton from "@/components/ui/motion/FuseButton";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FileLink, FormDialog, KeyVals, Status, useAction, useConfirm, LoadError } from "@/components/biz";
import { AiVerdict, ApprovalChain, BudgetPanel, money, settleLabel, useCategories, useRoles } from "./common";
import { fmtDay } from "../dayText";
import { useCompanyName } from "../hr/common";
import { rateText } from "../finance/common";

/**
 * Approve or reject the step this person holds (the approval engine checks the role). Deciding is irreversible on the
 * server, so it waits a few seconds before it is sent. Approve is a Fuse Button (P21 H2): the fuse burns inside it for
 * the Undo time and `send` goes out when it ends. Reject (a reason first) and the phone's swipe have no button left to
 * burn in, so they wait behind the Undo toast (`decide`, lib/undo): `onPending(true)` hides the item, `onPending(false)`
 * brings it back on Undo or failure, `onDone` reloads once the decision is sent.
 */
/** The decision itself, shared by the buttons and the phone's swipe (P18A): `can` says whether this person holds the step. */
export function useDecision(approval, { onDone, onPending, label = "claim" } = {}) {
  const { roles } = useRoles();
  const [sent, setSent] = useState(false);
  const step = approval?.status === "pending" ? approval.steps[approval.current] : null;
  const can = !!step && !sent && (roles.includes(step.role) || roles.includes("super_admin"));
  const decide = (approve, comment = null) => {
    setSent(true); onPending?.(true);
    deferWithUndo({
      message: `${approve ? "Approved" : "Rejected"} this ${label}`,
      cue: approve ? "approve" : "reject",
      run: () => api.post(`/approvals/${approval.id}/decide`, { approve, comment }),
      onUndo: () => { setSent(false); onPending?.(false); },
      onFail: () => { setSent(false); onPending?.(false); },
      onDone: () => onDone?.(),
    });
  };
  // the fuse has already given the Undo time: send now, and hide the item once it is on its way
  const send = (approve, comment = null) => {
    setSent(true); onPending?.(true);
    return api.post(`/approvals/${approval.id}/decide`, { approve, comment })
      .then(() => onDone?.(), (e) => { toast.error(errorText(e)); setSent(false); onPending?.(false); });
  };
  return { can, decide, send };
}

export function DecideButtons({ approval, onDone, onPending, label = "claim" }) {
  const [open, setOpen] = useState(false);
  const [why, setWhy] = useState("");
  const [fused, setFused] = useState(false);
  const { can, decide: later, send } = useDecision(approval, { onDone, onPending, label });
  if (!can) return null;
  const reject = () => {
    const comment = why;
    setOpen(false); setWhy("");
    later(false, comment);
  };
  return (
    <>
      <FuseButton label="Approve" doneLabel="Approved" cue="approve" onPhaseChange={(p) => setFused(p !== "idle")} onCommit={() => send(true)} />
      <Button variant="danger" disabled={fused} onClick={() => setOpen(true)}>Reject</Button>
      <FormDialog open={open} onOpenChange={setOpen} title="Reject" submitLabel="Reject" onSubmit={reject}
        description="The person sees your reason.">
        <Input label="Reason" required value={why} onChange={(e) => setWhy(e.target.value)} />
      </FormDialog>
    </>
  );
}

/** The ledger entry the approved claim posted. Finance sees the lines and a link to the ledger; others the number. */
function LedgerEntry({ journal }) {
  const { can } = useAuth();
  const fin = can("finance");
  const { data: je } = useApi(fin ? `/finance/journals/${journal.id}` : null);
  const cur = je?.currency;
  return (
    <Card title="In the ledger" actions={fin && <Link className="text-sm text-jb-soft hover:underline" to={`/finance/journal-entries?q=${encodeURIComponent(journal.number)}`}>Open the ledger</Link>}>
      <p className="text-sm text-white/70" data-testid="claim-journal">Journal entry <span className="font-semibold text-white">{journal.number}</span>, posted {fmtDay(journal.date)}</p>
      {je?.lines?.length > 0 && (
        <table className="mt-3 w-full text-sm">
          <thead><tr className="text-left text-xs text-white/50"><th className="py-1 font-medium">Account</th><th className="py-1 text-right font-medium">Debit</th><th className="py-1 text-right font-medium">Credit</th></tr></thead>
          <tbody>
            {je.lines.map((ln, i) => (
              <tr key={i} className="border-t border-white/5">
                <td className="py-1.5 text-white/80">{ln.account} {ln.account_name}</td>
                <td className="py-1.5 text-right tabular-nums">{ln.debit_minor ? money(ln.debit_minor, cur) : ""}</td>
                <td className="py-1.5 text-right tabular-nums">{ln.credit_minor ? money(ln.credit_minor, cur) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

export default function ClaimDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { user, finance } = useRoles();
  const { can } = useAuth();
  const cats = useCategories();
  const coName = useCompanyName();
  const { data: c, error, reload } = useApi(`/expenses/claims/${id}`);
  const [run, busy] = useAction();
  const [vOpen, setVOpen] = useState(false);
  const [v, setV] = useState({});
  const [confirmUi, ask] = useConfirm();
  if (error) return <LoadError error={error} to="/expenses" back="My claims" />;
  if (!c) return null;
  const mine = c.employee?.id === user?.id;
  const foreign = c.original && c.original.currency !== c.currency;
  const act = async (key, fn, msg) => { if (await run(key, fn, msg)) reload(); };
  return (
    <>
      <Link to={mine ? "/expenses" : "/expenses/approvals"} className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> {mine ? "My claims" : "Approvals"}</Link>
      <PageHeader title={<>{c.merchant || "Claim"} · <span className="whitespace-nowrap">{c.number}</span></>} sub={`${c.employee?.name}${c.department ? `, ${c.department}` : ""} · ${coName(c.company_id)}`}
        actions={<>
          {mine && c.status === "draft" && <Button busy={busy === "submit"} onClick={() => act("submit", () => api.post(`/expenses/claims/${id}/submit`), "Sent for approval")}>Submit for approval</Button>}
          {mine && c.status === "submitted" && <Button variant="ghost" busy={busy === "wd"} onClick={() => ask({ title: "Withdraw this claim?", text: "It leaves the approvers' queue and goes back to draft, so you can fix it and submit again or delete it.", action: "Withdraw", keep: "Keep it submitted" },
            async () => { if (await run("wd", () => api.post(`/expenses/claims/${id}/withdraw`), "Claim withdrawn. It is a draft again.")) reload(); })}>Withdraw</Button>}
          {mine && c.status === "rejected" && <Button busy={busy === "wd"} onClick={() => act("wd", () => api.post(`/expenses/claims/${id}/withdraw`), "Claim reopened as a draft. Fix it and submit again.")}>Edit and resubmit</Button>}
          {mine && c.status === "draft" && <Button variant="ghost" busy={busy === "del"} onClick={() => ask({ title: "Delete this draft?", text: "The draft and its receipt are removed. This can't be undone.", action: "Delete draft", keep: "Keep it", hold: true },
            async () => { if (await run("del", () => api.delete(`/expenses/claims/${id}`), "Draft deleted")) nav("/expenses"); })}>Delete draft</Button>}
          {finance && c.status === "submitted" && c.ai?.status === "unsure" && !c.ai?.verified_by &&
            <Button variant="ghost" onClick={() => { setV({ category: c.category, note: "" }); setVOpen(true); }}>Mark receipt checked</Button>}
          <DecideButtons approval={c.approval} onDone={reload} />
        </>} />
      <section className="card mb-5 p-6">
        <p className="break-words text-3xl font-bold tracking-tight tabular-nums text-white sm:text-4xl">{money(c.original?.amount_minor, c.original?.currency)}</p>
        <p className="mt-1 text-sm text-white/70">
          {cats.label(c.category)}{foreign ? ` · booked as ${money(c.amount_minor, c.currency)} (rate ${rateText(c.fx_rate)})` : ""}
        </p>
        <div className="mt-6"><KeyVals items={[["Status", <Status value={c.status} />], ["Receipt date", fmtDay(c.date)], ["Paid with", settleLabel(c.settle_via)],
          c.advance_number && ["Advance", <Link className="text-jb-soft" to={`/expenses/advances/${c.advance_id}`}>{c.advance_number}</Link>],
          ["Receipt", c.receipt?.file ? <FileLink file={c.receipt.file} /> : "None attached"], c.approved_on && ["Approved on", c.approved_on],
          c.journal && ["Journal entry", can("finance")
            ? <Link className="text-jb-soft" to={`/finance/journal-entries?q=${encodeURIComponent(c.journal.number)}`}>{c.journal.number}</Link>
            : c.journal.number],
          ["What for", c.description]]} /></div>
        {c.note && <p className="mt-4 text-sm text-white/60">{c.note}</p>}
        {c.rejection && <div className="mt-4"><Alert kind="warning">Rejected: {c.rejection}</Alert></div>}
        {c.status === "approved" && c.settle_via === "reimbursement" && <p className="mt-4 text-sm text-jb-soft">Queued for the next payroll. Accounting has been notified.</p>}
      </section>
      <div className="grid gap-5 lg:grid-cols-2">
        <AiVerdict ai={c.ai} categoryLabel={cats.label} />
        {c.budget ? <BudgetPanel budget={c.budget} /> : !mine && <Card title="Budget check"><p className="text-sm text-white/50">Checked against the budgets when the claim is submitted.</p></Card>}
        <ApprovalChain approval={c.approval} />
        {c.journal && <LedgerEntry journal={c.journal} />}
      </div>
      {confirmUi}
      <FormDialog open={vOpen} onOpenChange={setVOpen} title="Mark receipt checked" busy={busy === "v"} submitLabel="Confirm"
        description="You looked at the receipt and it is genuine. Correct the category if needed."
        onSubmit={async () => { if (await run("v", () => api.post(`/expenses/claims/${id}/verify`, v), "Receipt marked checked")) { setVOpen(false); reload(); } }}>
        <Select label="Category" value={v.category || ""} onChange={(e) => setV({ ...v, category: e.target.value })} options={cats.items.map((x) => ({ value: x.key, label: x.label }))} />
        <Input label="Note" value={v.note || ""} onChange={(e) => setV({ ...v, note: e.target.value })} />
      </FormDialog>
    </>
  );
}
