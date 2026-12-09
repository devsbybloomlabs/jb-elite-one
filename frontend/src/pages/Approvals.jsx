import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { deferWithUndo } from "@/lib/undo";
import { fmtDateTime, fmtMoney, roleLabel } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Input, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import StatefulButton from "@/components/ui/motion/StatefulButton";
import { FileLink, FormDialog } from "@/components/biz";
import { fileUrl } from "@/lib/api";
import { fmtDay, fmtRange } from "./dayText";
import { AiVerdict, BudgetPanel, settleLabel, useCategories } from "./expenses/common";
import { useLive } from "@/lib/live";
import { usePullToRefresh } from "@/lib/pullToRefresh";
import Timeline from "@/components/ui/motion/Timeline";

const STATUS_TONE = { pending: "amber", approved: "green", rejected: "red" };
const STATUS_TEXT = { pending: "Pending", approved: "Approved", rejected: "Rejected", skipped: "Skipped" };
const statusText = (s) => STATUS_TEXT[s] || (s ? s[0].toUpperCase() + s.slice(1).replace(/_/g, " ") : "");
// FIN-24 / PLAT-35: document types in words, not the stored keys
const TYPE_TEXT = {
  expense: "Expense", purchase: "Purchase", payment: "Payment", discount: "Discount", journal: "Journal",
  cash_advance: "Cash advance", leave: "Leave", overtime: "Overtime", payroll: "Payroll", commission: "Commission",
  admin_request: "Admin request", pm_parts_quote: "PM parts quote", po: "Purchase order", purchase_request: "Purchase request",
};
export const typeText = (t) => TYPE_TEXT[t] || statusText(t);
const NO_AMOUNT = ["leave", "overtime", "admin_request", "purchase_request"];
const amount = (a) => (a.doc_type === "discount" ? `${a.pct}%` : NO_AMOUNT.includes(a.doc_type) ? "" : fmtMoney(a.amount_minor, a.currency));

// the approval trail as a timeline: a rail that draws in, a dot per step, the waiting step pulsing
const DOT_TONE = { approved: "green", rejected: "red" };
function Steps({ a }) {
  return (
    <Timeline dense items={a.steps.map((s, i) => {
      const now = a.status === "pending" && i === a.current;
      return {
        key: i, now, tone: DOT_TONE[s.status] || (now ? "blue" : "muted"),
        content: (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge tone={STATUS_TONE[s.status] || (i === a.current ? "blue" : "neutral")}>{statusText(s.status)}</Badge>
            <span className="font-medium">{roleLabel(s.role)}</span>
            {s.decided_by && <span className="text-white/50">by {s.decided_by.name} · {fmtDateTime(s.decided_at)}</span>}
            {s.comment && <span className="text-white/60">“{s.comment}”</span>}
          </div>
        ),
      };
    })} />
  );
}

/** FIN-6/FIN-22: the request itself (leave dates and balance, overtime, admin requests), so the approver can decide
 * from the card without opening a page their role may not reach. */
function Facts({ doc }) {
  const value = (f) => (f.kind === "date_range" ? fmtRange(f.start, f.end) : f.kind === "date" ? fmtDay(f.value) : f.value);
  return (
    <div className="rounded-xl bg-ink-900 p-3 text-sm" data-testid="approval-document">
      <p className="font-medium">{doc.label}</p>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        {doc.facts.map((f) => (
          <div key={f.label} className="contents">
            <dt className="text-white/50">{f.label}</dt>
            <dd className={f.tone === "red" ? "text-red-300" : "text-white/80"}>{value(f)}</dd>
          </div>
        ))}
      </dl>
      {doc.history && (
        <div className="mt-3 border-t border-white/[0.06] pt-2">
          <p className="text-xs font-medium text-white/50">{doc.history_title}</p>
          {doc.history.length ? (
            <ul className="mt-1 space-y-0.5 text-white/70">
              {doc.history.map((h, i) => <li key={i}>{h.label}, {fmtRange(h.start, h.end)} ({h.days} day{h.days === 1 ? "" : "s"}, {statusText(h.status).toLowerCase()})</li>)}
            </ul>
          ) : <p className="mt-1 text-white/50">None</p>}
        </div>
      )}
    </div>
  );
}

/** FIN-22: the claim behind an expense approval: receipt photo, merchant, date, AI check and budget position. */
function ExpenseFacts({ id }) {
  const { data: c } = useApi(`/expenses/claims/${id}`);
  const cats = useCategories();
  const [broken, setBroken] = useState(false);
  if (!c) return null;
  const file = c.receipt?.file;
  // A file that says it is an image but does not load (bad upload) falls back to the Receipt link below.
  const image = file && !broken && /^image\//.test(file.content_type || "");
  return (
    <div className="space-y-3" data-testid="approval-claim">
      <div className="flex flex-col gap-3 rounded-xl bg-ink-900 p-3 text-sm sm:flex-row">
        {image && (
          <a href={fileUrl(file.id)} target="_blank" rel="noreferrer" className="shrink-0">
            <img src={fileUrl(file.id)} alt={`Receipt for ${c.number}`} className="h-40 w-full rounded-lg object-cover sm:w-32" onError={() => setBroken(true)} />
          </a>
        )}
        <dl className="grid flex-1 grid-cols-[auto_1fr] content-start gap-x-4 gap-y-1.5">
          <dt className="text-white/50">Merchant</dt><dd className="text-white/80">{c.merchant || "Not given"}</dd>
          <dt className="text-white/50">Receipt date</dt><dd className="text-white/80">{fmtDay(c.date)}</dd>
          <dt className="text-white/50">Category</dt><dd className="text-white/80">{cats.label(c.category)}</dd>
          <dt className="text-white/50">Amount</dt><dd className="text-white/80">{fmtMoney(c.original?.amount_minor ?? c.amount_minor, c.original?.currency || c.currency)}</dd>
          <dt className="text-white/50">Paid with</dt><dd className="text-white/80">{settleLabel(c.settle_via)}</dd>
          {c.description && <><dt className="text-white/50">What for</dt><dd className="text-white/80">{c.description}</dd></>}
          <dt className="text-white/50">Receipt</dt><dd className="text-white/80">{file ? <FileLink file={file} /> : "None attached"}</dd>
        </dl>
      </div>
      <AiVerdict ai={c.ai} categoryLabel={cats.label} />
      <BudgetPanel budget={c.budget} />
    </div>
  );
}

function Detail({ id, onDecide }) {
  const { data: a, error } = useApi(`/approvals/${id}`);
  const [comment, setComment] = useState("");
  const [err, setErr] = useState("");
  const box = useRef(null);
  // the button shows its tick first (StatefulButton), then the decision goes behind the Undo toast
  const check = (approve) => {
    if (!approve && comment.trim().length < 3) { setErr("Say why you are rejecting it, so the requester knows what to change."); box.current?.focus(); return false; }
    setErr("");
    return true;
  };
  const decide = (approve) => onDecide(a, approve, comment.trim() || null);
  if (error) return <Alert>{error}</Alert>;
  if (!a) return null;
  return (
    <div className="card space-y-4 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={STATUS_TONE[a.status]}>{statusText(a.status)}</Badge>
        <Badge>{typeText(a.doc_type)}</Badge>
        <h2 className="text-lg font-semibold">{a.title}</h2>
        <span className="ml-auto text-lg font-bold">{amount(a)}</span>
      </div>
      <p className="text-sm text-white/60">Requested by {a.requester.name} · {fmtDateTime(a.created_at)}{a.reason ? ` · ${a.reason}` : ""}</p>
      {a.basis?.rate_date && a.currency !== "PHP" && (
        <p className="text-xs text-white/40">Checked against limits as {fmtMoney(a.basis.php_amount_minor, "PHP")} at the BSP rate of {a.basis.rate_date}</p>
      )}
      <Steps a={a} />
      {a.document && !a.document.facts && (
        <div className="rounded-xl bg-ink-900 p-3 text-sm" data-testid="approval-document">
          <p className="font-medium">{a.document.label}</p>
          <p className="mt-1 text-white/70">
            Total {fmtMoney(a.document.total_minor, a.document.currency)}
            {a.document.list_total_minor ? ` against ${fmtMoney(a.document.list_total_minor, a.document.currency)} at list` : ""}
            {a.document.discount_minor ? `, a discount of ${fmtMoney(a.document.discount_minor, a.document.currency)}` : ""}
          </p>
          {a.document.lines?.length > 0 && (
            <ul className="mt-2 space-y-1 text-white/70">
              {a.document.lines.map((l, i) => (
                <li key={i} className="flex flex-wrap justify-between gap-2">
                  <span>{l.qty} x {l.sku}{l.discount_pct ? ` (${l.discount_pct}% off)` : ""}</span>
                  <span className="tabular-nums">{fmtMoney(l.line_total_minor, a.document.currency)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {a.document?.facts && <Facts doc={a.document} />}
      {a.doc_type === "expense" && <ExpenseFacts id={a.doc_id} />}
      {a.link && <Link className="text-sm text-jb-soft underline" to={a.link}>Open the document</Link>}
      {a.status === "pending" && a.can_decide === false && (
        <p className="border-t border-white/[0.06] pt-4 text-sm text-white/60">Waiting for {roleLabel(a.steps[a.current]?.role || "")} to decide this step.</p>
      )}
      {a.status === "pending" && a.can_decide !== false && (
        <div className="space-y-3 border-t border-white/[0.06] pt-4">
          <Input ref={box} label="Comment (required to reject)" value={comment} onChange={(e) => setComment(e.target.value)} />
          <Alert kind="warning">{err}</Alert>
          <div className="flex flex-wrap gap-2">
            <StatefulButton info="Approve" onClick={() => check(true)} onSuccess={() => decide(true)}>Approve</StatefulButton>
            <StatefulButton info="Reject" variant="danger" onClick={() => check(false)} onSuccess={() => decide(false)}>Reject</StatefulButton>
          </div>
        </div>
      )}
    </div>
  );
}

export default function Approvals() {
  const { id } = useParams();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [tab, setTab] = useState(["inbox", "mine", "all"].includes(sp.get("tab")) ? sp.get("tab") : "inbox");
  const { data, loading, error, reload } = useApi(`/approvals/${tab}`);
  const { data: allPending } = useApi("/approvals/all");
  // OPS-03: a requester who opens their own request from a document has nothing waiting on them, so show their requests
  const flipped = useRef(false);
  useEffect(() => {
    if (id && tab === "inbox" && data && !data.items.length && !flipped.current) { flipped.current = true; setTab("mine"); }
  }, [id, tab, data]);
  const [q, setQ] = useState("");
  usePullToRefresh(() => reload());          // P18A: pull down on a phone
  useLive(["approval", "resync"], reload);   // a new request, or one decided by someone else, shows up at once
  const [rejecting, setRejecting] = useState(null);  // the row whose reject reason is being asked (swipe left)
  const [why, setWhy] = useState("");
  const [gone, setGone] = useState(() => new Set());  // decided here and waiting out the Undo time: out of the list at once
  useEffect(() => { if (id) window.scrollTo({ top: 0, behavior: "smooth" }); }, [id]);
  const needle = q.trim().toLowerCase();
  const rows = data?.items?.filter((x) => !gone.has(x.id) && (!needle || `${x.title} ${typeText(x.doc_type)} ${x.requester?.name || ""}`.toLowerCase().includes(needle)));
  const setHidden = (aid, on) => setGone((s) => { const n = new Set(s); if (on) n.add(aid); else n.delete(aid); return n; });
  const onDecide = (a, approve, comment) => {
    const i = (rows || []).findIndex((x) => x.id === a.id);
    const next = (rows || []).filter((x) => x.id !== a.id)[Math.max(0, i)];
    const after = approve && a.status === "pending" ? a.steps?.[a.current + 1] : null;  // SALES-09: the chain goes on  // the item that slides into this one's place
    const viewing = id === a.id;  // decided from its own page; a swipe on another row leaves the page where it is
    setHidden(a.id, true);
    if (viewing) nav(next ? `/approvals/${next.id}` : "/approvals", { replace: true });
    deferWithUndo({
      message: after ? `Approved: ${a.title}. Next: ${roleLabel(after.role)}` : `${approve ? "Approved" : "Rejected"}: ${a.title}`,
      cue: approve ? "approve" : "reject",
      run: () => api.post(`/approvals/${a.id}/decide`, { approve, comment }),
      onUndo: () => { setHidden(a.id, false); if (viewing) nav(`/approvals/${a.id}`, { replace: true }); },
      onDone: () => reload(),
      onFail: () => setHidden(a.id, false),
    });
  };
  // P18A: on a phone, swipe a waiting row right to approve, left to reject (which asks the reason in a small sheet)
  const swipeActions = tab === "inbox" ? (a, i) => (a.status === "pending" ? {
    hint: i === 0,
    right: { label: "Approve", Icon: Check, color: "#16a34a", onCommit: () => onDecide(a, true, null) },
    left: { label: "Reject", Icon: X, color: "#dc2626", collapse: false, onCommit: () => { setWhy(""); setRejecting(a); } },
  } : null) : undefined;
  const submitReject = () => {
    if (why.trim().length < 3) return;
    const a = rejecting;
    setRejecting(null);
    onDecide(a, false, why.trim());
  };
  return (
    <>
      <PageHeader title="Sign-off Desk" plain="Approvals" sub="Expenses, advances, purchases, payments, discounts, journals, payroll, commissions, leave and requests routed by the authority matrix."
        actions={<>
          <Button variant={tab === "inbox" ? "primary" : "ghost"} onClick={() => setTab("inbox")}>Waiting on me</Button>
          <Button variant={tab === "mine" ? "primary" : "ghost"} onClick={() => setTab("mine")}>My requests</Button>
          <Button variant={tab === "all" ? "primary" : "ghost"} onClick={() => setTab("all")}>Everyone's pending{allPending ? ` (${allPending.items.length})` : ""}</Button>
        </>} />
      {id && !gone.has(id) && <div className="mb-4"><Detail id={id} key={id} onDecide={onDecide} /></div>}
      <div className="mb-4"><Input aria-label="Search approvals" className="w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by title, type or requester" /></div>
      <DataTable loading={loading} error={error} rows={rows} exportDataset={rows?.length ? "approvals" : undefined}
        empty={tab === "inbox" ? <>Nothing is waiting on you.{allPending?.items.length > 0 && <> <button type="button" className="text-jb-soft underline" onClick={() => setTab("all")}>See everyone's pending ({allPending.items.length})</button></>}</>
          : tab === "all" ? "Nothing is pending anywhere." : "You haven't requested anything."}
        onRowClick={(a) => nav(`/approvals/${a.id}`)} swipeActions={swipeActions}
        columns={[
          { key: "status", label: "Status", render: (a) => <Badge tone={STATUS_TONE[a.status]}>{statusText(a.status)}</Badge> },
          { key: "doc_type", label: "Type", render: (a) => typeText(a.doc_type) },
          { key: "title", label: "Title" },
          { key: "amount", label: "Amount", className: "text-right", render: amount },
          { key: "step", label: "Waiting on", render: (a) => (a.status === "pending" ? roleLabel(a.steps[a.current].role) : "") },
          { key: "created_at", label: "Requested", render: (a) => fmtDateTime(a.created_at) },
        ]} />
      <FormDialog open={!!rejecting} onOpenChange={(o) => { if (!o) setRejecting(null); }} title="Reject this request" submitLabel="Reject"
        submitDisabled={why.trim().length < 3} onSubmit={submitReject}
        description={rejecting ? `${rejecting.title}. The requester sees your reason, so say what to change.` : undefined}>
        <Input label="Reason" required autoFocus value={why} onChange={(e) => setWhy(e.target.value)} />
      </FormDialog>
    </>
  );
}
