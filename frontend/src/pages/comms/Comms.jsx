import { useEffect, useState } from "react";
import { NotFound } from "@/components/layout/RouteNotice";
import { Link, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, Bot, Inbox as InboxIcon, Send } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney, plural, timeAgo } from "@/lib/format";
import { fmtDay } from "../service/common";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import Tasks from "./Tasks";
import { Card, CustomerPicker, FormDialog, KeyVals, SectionTabs, Status, TextArea, label, useAction, useConfirm } from "@/components/biz";
import FilterChips from "@/components/ui/FilterChips";

const CATEGORIES = ["rfq", "order_status", "supplier_update", "complaint", "invoice", "general", "spam"];
const CAT_LABEL = { rfq: "RFQ", order_status: "Order status", supplier_update: "Supplier update", complaint: "Complaint",
  invoice: "Invoice", general: "General", spam: "Spam" };
/** "sales" -> "Sales" (stored keys shown as words). */
const words = (s) => { const t = label(s); return t ? t[0].toUpperCase() + t.slice(1) : null; };
const CHANNELS = [{ value: "email", label: "Email" }, { value: "whatsapp", label: "WhatsApp" }, { value: "viber", label: "Viber" },
  { value: "wechat", label: "WeChat" }];

// OPS-15: the grey second line only shows when it adds something to the subject ("RFQ: RFQ: x" repeats it)
const norm = (t) => String(t || "").toLowerCase().replace(/^(?:(?:re|fw|fwd)\s*:\s*)+/, "").replace(/[^a-z0-9]+/g, " ").trim();
function extraLine(m) {
  const sum = norm(m.summary);
  const subj = norm(m.subject);
  if (!sum || sum === subj || sum.endsWith(subj) || subj.endsWith(sum)) return "";
  return m.summary;
}
const pct = (c) => (c == null ? "" : `${Math.round(c * 100)}%`);

function SimulateDialog({ onOpenChange, onDone }) {
  const [f, setF] = useState({ channel: "email", from_email: "", from_name: "", subject: "", body: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const r = await run("s", () => api.post("/comms/mock/inbound", f), (res) => `Sorted as ${CAT_LABEL[res.data.category] || res.data.category}`);
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Simulate an inbound message" wide busy={busy === "s"} onSubmit={submit} submitLabel="Send to inbox"
      description="Demo only: drops a message into the mock mailbox and runs the AI on it, as if it arrived in Outlook or a messaging app.">
      <div className="grid gap-3 sm:grid-cols-3">
        <Select label="Channel" value={f.channel} onChange={set("channel")} options={CHANNELS} />
        <Input label={f.channel === "email" ? "From (email)" : "From (phone or email)"} required type={f.channel === "email" ? "email" : "text"}
          value={f.from_email} onChange={set("from_email")} />
        <Input label="Sender name" value={f.from_name} onChange={set("from_name")} />
      </div>
      <Input label="Subject" value={f.subject} onChange={set("subject")} />
      <TextArea label="Message" required rows={6} value={f.body} onChange={set("body")}
        placeholder="e.g. Please quote 10 pcs SKT-QFN-55 and 4 pcs CON-KLV-0457" />
    </FormDialog>
  );
}

function Inbox() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  // SALES-10: people without approval rights start on their own queue; the choice is remembered
  const [mine, setMineRaw] = useState(() => {
    const saved = typeof localStorage !== "undefined" ? localStorage.getItem("jb_desk_mine") : null;
    return saved != null ? saved === "1" : !can("comms", "approve");
  });
  const setMine = (v) => { setMineRaw(v); try { localStorage.setItem("jb_desk_mine", v ? "1" : "0"); } catch { /* private mode */ } };
  const [sim, setSim] = useState(false);
  const dq = useDebounced(q);
  const { data, loading, error, reload } = useApi("/comms/messages", { q: dq || undefined, category: category || undefined,
    status: status || undefined, mine: mine || undefined });
  // SALES-18: chip counts use the list's own filters (Assigned to me, status, search), so a count is what the chip opens
  const stats = useApi("/comms/stats", { listed: true, q: dq || undefined, status: status || undefined, mine: mine || undefined });
  const counts = stats.data?.by_category || {};
  return (
    <>
      <PageHeader title="Inbox" sub="Every email and message, read and sorted by the AI, routed to the right person."
        actions={stats.data?.mode === "mock" && can("comms", "create") && <Button variant="ghost" onClick={() => setSim(true)}><InboxIcon className="h-4 w-4" /> Simulate inbound</Button>} />
      <FilterChips aria-label="Category" value={category} onChange={setCategory}
        options={[{ value: "", label: "All" }, ...CATEGORIES.map((c) => ({ value: c, label: CAT_LABEL[c], count: stats.data ? counts[c] || 0 : null }))]} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Input aria-label="Search messages" placeholder="Search subject, sender" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        <Select aria-label="Status" className="w-48" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "", label: "Open and recent" }, ...["in_review", "assigned", "replied", "closed", "spam", "error"].map((s) => ({ value: s, label: label(s) }))]} />
        <label className="flex items-center gap-2 text-sm text-white/70">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="accent-jb" /> Assigned to me
        </label>
        {stats.data && <span className="ml-auto text-xs text-white/40">{plural(stats.data.my_open_tasks, "open task")} for you</span>}
      </div>
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="messages" onRowClick={(m) => nav(`/comms/${m.id}`)}
        empty="No messages match."
        columns={[
          { key: "received_at", label: "Received", className: "min-w-[104px]", render: (m) => <span className="whitespace-nowrap text-xs text-white/60">{timeAgo(m.received_at)}</span> },
          { key: "from", label: "From", render: (m) => (
            <div className="min-w-0"><p className="truncate">{m.from_name || m.from_email}</p>
              <p className="truncate text-xs text-white/40">{m.sender?.customer_name || m.sender?.supplier_name || label(m.sender?.type)}{m.channel !== "email" ? ` · ${m.channel}` : ""}</p></div>) },
          { key: "subject", label: "Subject", render: (m) => (
            <div className="min-w-0 max-w-[260px]"><p className="truncate font-medium" title={m.subject || ""}>{m.subject || "(no subject)"}</p>
              {extraLine(m) && <p className="truncate text-xs text-white/40">{extraLine(m)}</p>}</div>) },
          { key: "category", label: "Category", render: (m) => (m.category ? <span className="flex items-center gap-1"><Status value={m.category} /><span className="text-[11px] text-white/40">{pct(m.confidence)}</span></span> : "") },
          { key: "priority", label: "", render: (m) => (m.priority === "high" ? <Badge tone="red">high</Badge> : "") },
          { key: "status", label: "Status", className: "min-w-[112px]", render: (m) => <Status value={m.status} /> },
          { key: "assigned", label: "Owner", render: (m) => <span className="whitespace-nowrap text-xs">{m.assigned_to?.name || "-"}</span> },
        ]} />
      {sim && <SimulateDialog onOpenChange={setSim} onDone={(m) => { reload(); stats.reload(); nav(`/comms/${m.id}`); }} />}
    </>
  );
}

function ReplyCard({ msg, reload }) {
  const { can } = useAuth();
  const dr = msg.draft_reply;
  const [text, setText] = useState(dr?.text || "");
  const [run, busy] = useAction();
  useEffect(() => { setText(dr?.text || ""); }, [dr?.text]);
  if (["spam", "supplier_update"].includes(msg.category)) return null;
  const sent = dr?.status === "sent";
  const locked = dr?.status === "needs_review" && !can("comms", "approve");
  const dirty = text !== (dr?.text || "");
  const save = () => run("e", () => api.put(`/comms/messages/${msg.id}/reply`, { text }), "Reply saved").then((r) => r && reload());
  const send = async () => {
    // an approver sending a reply that needs review is the review: saving it marks it theirs and ready
    if ((dirty || dr?.status === "needs_review") && !(await run("e", () => api.put(`/comms/messages/${msg.id}/reply`, { text })))) return;
    if (await run("s", () => api.post(`/comms/messages/${msg.id}/reply/send`), "Reply sent")) reload();
  };
  const redraft = () => run("d", () => api.post(`/comms/messages/${msg.id}/draft-reply`), "New draft ready").then((r) => r && reload());
  return (
    <Card title={<span className="flex items-center gap-2"><Bot className="h-4 w-4 text-jb" /> Reply drafted by the AI</span>}
      actions={dr && (dr.status === "ready" ? <Badge tone="green">Ready to send</Badge> : <Status value={dr.status} />)}>
      {dr?.status === "needs_review" && (
        <p className="mb-3 flex items-start gap-2 rounded-xl bg-amber-400/10 p-3 text-sm text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{dr.reason}. A manager approves it in the <Link to="/ai/reviews" className="underline">AI review queue</Link> (or edits it here) before it can be sent.</span>
        </p>
      )}
      {sent && <p className="mb-3 text-sm text-emerald-300">Sent {fmtDateTime(dr.sent_at)} by {dr.sent_by?.name}.</p>}
      <TextArea label="Reply" rows={8} value={text} onChange={(e) => setText(e.target.value)} disabled={sent || locked || !can("comms", "edit")} />
      {!sent && can("comms", "edit") && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button onClick={send} busy={busy === "s"} disabled={locked || !text.trim()}>
            <Send className="h-4 w-4" /> Send reply
          </Button>
          {dirty && <Button variant="ghost" onClick={save} busy={busy === "e"} disabled={locked}>Save edit</Button>}
          <Button variant="ghost" onClick={redraft} busy={busy === "d"}>Draft again</Button>
        </div>
      )}
    </Card>
  );
}

function ActionLog({ actions }) {
  if (!actions?.length) return <p className="text-sm text-white/40">No AI actions yet.</p>;
  return (
    <ol className="space-y-2 text-sm">
      {actions.map((a, i) => (
        <li key={i} className="flex flex-wrap items-center gap-2">
          <span className="w-28 shrink-0 text-xs text-white/40">{fmtDateTime(a.at)}</span>
          <span className="font-medium">{label(a.kind)}</span>
          <Status value={a.outcome} context={a.kind} />
          {a.quotation_number && <span className="font-mono text-xs">{a.quotation_number}</span>}
          {a.po_number && <span className="font-mono text-xs">{a.po_number}{a.committed_date ? ` → ${fmtDay(a.committed_date)}` : ""}</span>}
          {a.reason && <span className="text-xs text-white/50">{a.reason}</span>}
        </li>
      ))}
    </ol>
  );
}

/** OPS-14: an unknown sender is matched to a customer or turned into a prospect, which unlocks drafting the quotation. */
function LinkSender({ msg, reload }) {
  const [run, busy] = useAction();
  const [code, setCode] = useState("");
  const [name, setName] = useState(msg.from_name || "");
  const link = (body, ok) => run("l", () => api.post(`/comms/messages/${msg.id}/link-customer`, body), ok).then((r) => r && reload());
  return (
    <div className="space-y-3 rounded-xl bg-inset p-3">
      <p className="text-sm font-medium text-white">Who is this?</p>
      <p className="text-xs text-white/55">The sender is not in your customers yet. Match them or add them as a prospect, then draft the quotation.</p>
      <CustomerPicker value={code} onChange={(c) => setCode(c.code)} label="Match to a customer" />
      <Button variant="ghost" disabled={!code} busy={busy === "l"} onClick={() => link({ customer_code: code }, "Sender matched")}>Match sender</Button>
      <div className="border-t border-white/10 pt-3">
        <Input label="Or add as a new prospect" value={name} onChange={(e) => setName(e.target.value)} placeholder="Company name" />
        <Button className="mt-2" variant="ghost" disabled={name.trim().length < 2} busy={busy === "l"} onClick={() => link({ new_name: name.trim() }, "Prospect created")}>Create prospect</Button>
      </div>
    </div>
  );
}

function MessageDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: m, error, reload } = useApi(`/comms/messages/${id}`);
  const { data: people } = useApi(can("comms", "edit") ? `/comms/messages/${id}/assignees` : null);
  const [cat, setCat] = useState("");
  const [to, setTo] = useState("");
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  if (error) return <Alert>{error}</Alert>;
  if (!m) return null;
  const recat = () => run("c", () => api.post(`/comms/messages/${id}/recategorize`, { category: cat }), "Re-sorted and routed").then((r) => r && (setCat(""), reload()));
  const reassign = () => run("r", () => api.post(`/comms/messages/${id}/reassign`, { user_id: to }), "Handed over; it is on their task list").then((r) => r && (setTo(""), reload()));
  const close = () => run("x", () => api.post(`/comms/messages/${id}/close`), "Closed").then((r) => r && reload());
  const quote = () => run("q", () => api.post(`/comms/messages/${id}/draft-quote`), (r) => (r.data.outcome === "done" ? `Drafted ${r.data.quotation_number}` : `Sent for review: ${r.data.reason}`)).then((r) => r && reload());
  const s = m.sender || {};
  return (
    <>
      {confirmUi}
      <PageHeader title={m.subject || "(no subject)"}
        sub={<>From {m.from_name ? `${m.from_name} <${m.from_email}>` : m.from_email} · {fmtDateTime(m.received_at)}{m.channel !== "email" ? ` · via ${m.channel}` : ""}</>}
        actions={<>
          <Link to="/comms"><Button variant="ghost">Back to inbox</Button></Link>
          {can("comms", "edit") && m.status !== "closed" && <Button variant="ghost" onClick={() => ask({ title: "Close this message?", text: "It leaves the open inbox. You can still find it under Closed.", action: "Close it", keep: "Keep it open" }, close)} busy={busy === "x"}>Mark as closed</Button>}
        </>} />
      {m.injection_flags?.length > 0 && (
        <Alert kind="warning">Possible instructions hidden in this message ({m.injection_flags.join("; ")}). The AI did not act on it; a person decides.</Alert>
      )}
      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <div className="space-y-5">
          <Card title="Message">
            {extraLine(m) && <p className="mb-3 flex items-start gap-2 text-sm text-white/70"><Bot className="mt-0.5 h-4 w-4 shrink-0 text-jb" />{extraLine(m)}</p>}
            <div className="whitespace-pre-wrap rounded-xl bg-ink-900 p-4 text-sm leading-relaxed text-white/85">{m.body}</div>
          </Card>
          <ReplyCard msg={m} reload={reload} />
          <Card title="What the AI did"><ActionLog actions={m.actions} /></Card>
        </div>
        <div className="space-y-5">
          <Card title="Sorting">
            <KeyVals narrow items={[
              ["Category", m.category ? <span className="flex items-center gap-1"><Status value={m.category} /> {pct(m.confidence)}</span> : "-"],
              ["Status", <Status value={m.status} />],
              ["Priority", words(m.priority)],
              ["Department", words(m.department)],
              ["Owner", m.assigned_to?.name],
              ["Task due", m.task ? fmtDateTime(m.task.due_at) : null],
            ]} />
            {m.review_reason && <p className="mt-3 text-xs text-amber-300">Escalated: {m.review_reason}</p>}
            {can("comms", "edit") && (
              <div className="mt-4 flex items-end gap-2">
                <Select label="Correct the category" className="flex-1" value={cat} onChange={(e) => setCat(e.target.value)} placeholder="Choose"
                  options={CATEGORIES.map((c) => ({ value: c, label: CAT_LABEL[c] }))} />
                <Button variant="ghost" onClick={recat} disabled={!cat} busy={busy === "c"}>Apply</Button>
              </div>
            )}
            {can("comms", "edit") && m.status !== "closed" && (people?.items || []).length > 0 && (
              <div className="mt-3 flex items-end gap-2">
                <Select label="Hand it to" className="flex-1" value={to} onChange={(e) => setTo(e.target.value)} placeholder="Choose a colleague"
                  options={people.items.filter((p) => p.id !== m.assigned_to?.id).map((p) => ({ value: p.id, label: p.department ? `${p.name} (${p.department})` : p.name }))} />
                <Button variant="ghost" onClick={reassign} disabled={!to} busy={busy === "r"}>Hand over</Button>
              </div>
            )}
          </Card>
          <Card title="Sender">
            <KeyVals narrow items={[
              ["Matched as", label(s.type)],
              s.customer_name && ["Customer", <Link className="text-jb-soft underline" to={`/sales/customers/${s.customer_code}`}>{s.customer_name}</Link>],
              s.supplier_name && ["Supplier", s.supplier_name],
              s.name && ["Contact", s.name],
            ]} />
          </Card>
          {(m.category === "rfq" || m.quotation) && (
            <Card title="Quotation">
              {m.quotation ? (
                <div className="space-y-2 text-sm">
                  <div className="flex flex-wrap items-center gap-1.5"><Link className="font-mono text-jb-soft underline" to={`/sales/quotations/${m.quotation.id}`}>{m.quotation.number}</Link> <Status value={m.quotation.status} /></div>
                  <p className="tabular-nums">{fmtMoney(m.quotation.total_minor, m.quotation.currency)}</p>
                  <ul className="text-xs text-white/60">{m.quotation.lines.map((l) => <li key={l.sku}>{l.qty} x {l.sku}{l.shortfall ? ` (${l.shortfall} short)` : ""}</li>)}</ul>
                </div>
              ) : (
                <div className="space-y-3 text-sm text-white/60">
                  <p>No draft quotation yet.</p>
                  {s.type === "unknown" && can("comms", "edit") && can("sales", "create") && <LinkSender msg={m} reload={reload} />}
                  {can("comms", "edit") && can("sales", "create") && s.type !== "unknown" && <Button variant="ghost" onClick={quote} busy={busy === "q"}>Draft quotation with AI</Button>}
                </div>
              )}
            </Card>
          )}
          {m.links?.po_number && (
            <Card title="Purchase order">
              <Link className="font-mono text-sm text-jb-soft underline" to={`/purchasing/orders/${m.links.po_id}`}>{m.links.po_number}</Link>
            </Card>
          )}
          {m.reviews?.length > 0 && (
            <Card title="Sent to a person">
              <ul className="space-y-2 text-sm">
                {m.reviews.map((r) => <li key={r.id} className="flex flex-wrap items-center gap-2"><span>{r.label}</span><Status value={r.status} /><span className="text-xs text-white/40">{r.reason}</span></li>)}
              </ul>
              <Link to="/ai/reviews" className="mt-3 inline-block text-xs text-jb-soft underline">Open the AI review queue</Link>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

export default function Comms() {
  return (
    <>
      <SectionTabs tabs={[{ to: "/comms", label: "Inbox", end: true }, { to: "/comms/tasks", label: "Tasks" }]} />
      <Routes>
        <Route index element={<Inbox />} />
        <Route path="tasks" element={<Tasks />} />
        <Route path=":id" element={<MessageDetail />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}
