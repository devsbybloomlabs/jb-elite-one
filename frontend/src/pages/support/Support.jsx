import { useState } from "react";
import { NotFound } from "@/components/layout/RouteNotice";
import { Link, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, Bot, Hand, MessageSquare, Play, ShieldCheck, User } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import SearchPicker from "@/components/SearchPicker";
import { Card, FormDialog, KeyVals, SectionTabs, Status, TextArea, label, useAction, useConfirm } from "@/components/biz";
import { cn } from "@/lib/utils";
import { SkeletonCards } from "@/components/ui/Skeleton";

const secs = (s) => (s == null ? "-" : s < 1 ? "under 1 s" : s < 90 ? `${Math.round(s)}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`);

function Metrics({ data, loading }) {
  if (!data) return loading ? <SkeletonCards count={6} className="mb-5" /> : null;
  const tiles = [
    ["Requests (30 days)", data.requests],
    ["Avg first reply", secs(data.avg_first_reply)],
    [`Within ${Math.round(data.target_seconds / 60)} min target`, data.within_target_pct == null ? "-" : `${data.within_target_pct}%`],
    ["Avg resolution", secs(data.avg_resolution)],
    ["Waiting on staff", data.by_status?.waiting_staff || 0],
    ["Failures (24 h)", data.failures_24h],
  ];
  return (
    <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {tiles.map(([k, v]) => (
        <div key={k} className="card p-4">
          <p className="text-xs text-white/40">{k}</p>
          <p className="mt-1 text-xl font-bold tabular-nums">{v}</p>
        </div>
      ))}
    </div>
  );
}

function SimulateDialog({ onOpenChange, onDone }) {
  const [f, setF] = useState({ sender_id: "aad-demo-0001", sender_name: "Client", text: "", chat_id: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const body = { ...f, chat_id: f.chat_id || undefined };
    const r = await run("s", () => api.post("/support/mock/inbound", body), "Message delivered to the agent");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Simulate a Teams message" busy={busy === "s"} onSubmit={submit} submitLabel="Send"
      description="Demo only: a client message arrives as if from Microsoft Teams. Use the Teams id of a verified sender (a fresh demo database seeds aad-demo-0001 and aad-demo-0003); any other id arrives unverified.">
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Teams user id" required value={f.sender_id} onChange={set("sender_id")} />
        <Input label="Display name" value={f.sender_name} onChange={set("sender_name")} />
      </div>
      <Input label="Existing chat id (optional)" hint="Leave empty to start a new conversation" value={f.chat_id} onChange={set("chat_id")} />
      <TextArea label="Message" required rows={4} value={f.text} onChange={set("text")} placeholder="e.g. Where is my order?" />
    </FormDialog>
  );
}

function Conversations() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [mine, setMine] = useState(false);
  const [sim, setSim] = useState(false);
  const { data, loading, error, reload } = useApi("/support/conversations", { status: status || undefined, mine: mine || undefined });
  const { data: metrics, loading: metricsLoading } = useApi("/support/metrics");
  // the simulator only exists with the mock Teams connection (M365_MODE=mock), as Inbox does for mail
  const mock = metrics?.mode === "mock";
  return (
    <>
      <PageHeader title="Teams support" sub="Client conversations the AI answers in Microsoft Teams, with owner, status and response times."
        actions={mock && can("support", "create") && <Button onClick={() => setSim(true)}><MessageSquare className="h-4 w-4" /> Simulate Teams message</Button>} />
      <Metrics data={metrics} loading={metricsLoading} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Select aria-label="Conversation status" className="w-48" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "", label: "All" }, ...["open", "waiting_staff", "waiting_client", "resolved"].map((s) => ({ value: s, label: label(s) }))]} />
        <label className="flex items-center gap-2 text-sm text-white/70">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="accent-jb" /> Mine
        </label>
      </div>
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="support_conversations" empty="No conversations yet."
        onRowClick={(c) => nav(`/support/${c.id}`)}
        columns={[
          { key: "client", label: "Client", render: (c) => (
            <div className="min-w-0"><p className="truncate">{c.client?.customer_name || <span className="text-amber-300">Unverified sender</span>}</p>
              <p className="truncate text-xs text-white/40">{c.client?.name || c.sender_name}</p></div>) },
          { key: "last_text", label: "Last message", className: "max-w-[14rem]", render: (c) => <p className="max-w-[14rem] truncate text-sm text-white/70" title={c.last_text}>{c.last_text}</p> },
          { key: "status", label: "Status", render: (c) => <Status value={c.status} /> },
          { key: "ai", label: "AI", render: (c) => (c.ai_paused ? <Badge tone="amber">paused</Badge> : <Badge tone="blue">on</Badge>) },
          { key: "owner", label: "Owner", className: "min-w-[100px]", render: (c) => <span className="whitespace-nowrap text-xs">{c.owner?.name || "-"}</span> },
          { key: "sla", label: "Waiting", className: "min-w-[96px]", render: (c) => (c.waiting_seconds != null ? <Badge tone={c.sla_breached ? "red" : "amber"}>{secs(c.waiting_seconds)}</Badge> : "") },
          { key: "last_message_at", label: "Updated", className: "min-w-[96px]", render: (c) => <span className="whitespace-nowrap text-xs text-white/50">{timeAgo(c.last_message_at)}</span> },
        ]} />
      {sim && <SimulateDialog onOpenChange={setSim} onDone={(r) => { reload(); if (r.conversation_id) nav(`/support/${r.conversation_id}`); }} />}
    </>
  );
}

function Bubble({ m }) {
  const out = m.direction === "out";
  const who = m.author?.type;
  return (
    <div className={cn("flex", out ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[85%] rounded-2xl px-4 py-2.5 text-sm", out ? (who === "staff" ? "bg-emerald-500/15" : "bg-jb/15") : "bg-white/5")}>
        <div className="mb-1 flex flex-wrap items-center gap-1.5 text-[11px] text-white/45">
          {who === "ai" ? <Bot className="h-3 w-3" /> : <User className="h-3 w-3" />}
          {m.author?.name || label(who)} · {fmtDateTime(m.at)}
          {m.tool && <Badge tone="neutral">{label(m.tool)}</Badge>}
          {m.result && (m.result.done && m.result.verified ? <Badge tone="green">verified</Badge> : m.result.partial ? <Badge tone="amber">not done yet</Badge> : null)}
          {out && m.delivered === false && <Badge tone="red">not delivered</Badge>}
        </div>
        <p className="whitespace-pre-wrap">{m.text}</p>
      </div>
    </div>
  );
}

function LinkContact({ conv, onOpenChange, onDone }) {
  const [picked, setPicked] = useState(null);
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const contact = picked?.id || "";
  const submit = async () => {
    if (await run("l", () => api.post(`/support/conversations/${conv.id}/link-contact`, { contact_id: contact }), "Sender verified")) { onOpenChange(false); onDone(); }
  };
  const unlink = async () => {
    if (await run("u", () => api.post(`/support/contacts/${contact}/unlink-teams`), `${picked.name} unlinked from their Teams account`)) setPicked({ ...picked, teams_linked: false });
  };
  // TMS-03: searched on the server (contact name or email, customer name or code), so every contact can be found
  const load = (q) => api.get("/support/contacts", { params: { q: q || undefined, limit: 30 } }).then((r) => r.data.items);
  return (
    <FormDialog open onOpenChange={onOpenChange} title="Verify this Teams sender" busy={busy === "l"} onSubmit={submit} submitLabel="Verify and link"
      description={`Link "${conv.sender_name}" to a client contact. From now on the AI recognises them by their Teams account, never by what they type.`}>
      <SearchPicker label="Contact" value={contact} onChange={setPicked} load={load}
        placeholder="Search contact, email or customer" emptyText="No active contact matches."
        selectedLabel={picked ? `${picked.name} (${picked.customer_name || picked.customer_code})` : ""}
        getLabel={(c) => `${c.name}${c.title ? ` - ${c.title}` : ""} (${c.customer_name || c.customer_code})`}
        getSub={(c) => [c.customer_code, c.email, c.teams_linked ? "linked to a Teams account" : ""].filter(Boolean).join(" · ")} />
      {picked?.teams_linked && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-200">
          <span className="min-w-0 flex-1">{picked.name} is already linked to a Teams account. Unlink it first to link this sender instead.</span>
          <Button type="button" variant="ghost" busy={busy === "u"} onClick={() => ask({ title: `Unlink ${picked.name} from Teams?`, text: "The AI will stop recognising them by their Teams account until a sender is verified again.", action: "Unlink", keep: "Keep it linked" }, unlink)}>Unlink Teams account</Button>
        </div>
      )}
      {confirmUi}
    </FormDialog>
  );
}

// SALES-27: audit actions in words ("support.ai_paused" read "ai paused")
const AUDIT_TEXT = {
  "support.ai_paused": "AI paused, staff took over", "support.ai_resumed": "AI resumed", "support.client_verified": "Sender verified",
  "support.reply": "Replied", "support.request": "Request received", "support.resolved": "Marked resolved",
  "support.technical_answer": "AI answered a technical question", "support.action.create_ticket": "Ticket opened",
  "support.action.order_status": "Order status shared", "support.action.request_reschedule": "Reschedule requested",
  "support.action.technical_query": "Technical question passed on",
};
const auditText = (a) => {
  if (AUDIT_TEXT[a]) return AUDIT_TEXT[a];
  const t = (a || "").replace(/^support\.(action\.)?/, "").replace(/[._]/g, " ").replace(/\bai\b/g, "AI").trim();
  return t ? t[0].toUpperCase() + t.slice(1) : "-";
};

function ConversationDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: c, error, reload } = useApi(`/support/conversations/${id}`);
  const [text, setText] = useState("");
  const [linking, setLinking] = useState(false);
  const [unlinking, setUnlinking] = useState(false);
  const [run, busy] = useAction();
  if (error) return <Alert>{error}</Alert>;
  if (!c) return null;
  const act = (k, path, msg) => run(k, () => api.post(`/support/conversations/${id}/${path}`), msg).then((r) => r && reload());
  const reply = async () => {
    if (await run("r", () => api.post(`/support/conversations/${id}/reply`, { text }), "Sent to Teams; AI paused here")) { setText(""); reload(); }
  };
  const sla = c.sla?.[0];
  return (
    <>
      <PageHeader title={c.client?.customer_code ? <Link className="hover:underline" to={`/sales/customers/${c.client.customer_code}`}>{c.client.customer_name}</Link> : "Unverified Teams sender"} sub={`${c.client?.name || c.sender_name} · Teams chat${c.created_at ? ` since ${fmtDateTime(c.created_at)}` : ""}`}
        actions={<>
          <Link to="/support"><Button variant="ghost">Back</Button></Link>
          {can("support", "edit") && (c.ai_paused
            ? <Button variant="ghost" onClick={() => act("p", "resume", "AI resumed")} busy={busy === "p"}><Play className="h-4 w-4" /> Resume AI</Button>
            : <Button variant="ghost" onClick={() => act("p", "pause", "AI paused; you own this conversation")} busy={busy === "p"}><Hand className="h-4 w-4" /> Take over</Button>)}
          {can("support", "edit") && c.status !== "resolved" && <Button variant="ghost" onClick={() => act("x", "close", "Resolved")} busy={busy === "x"}>Mark resolved</Button>}
        </>} />
      {!c.client && (
        <Alert kind="warning">
          This sender isn't linked to a verified client, so the AI won't share any records.
          {can("support", "approve") && <> <button type="button" className="underline" onClick={() => setLinking(true)}>Verify sender</button></>}
        </Alert>
      )}
      {c.flags?.length > 0 && <Alert kind="warning">Possible hidden instructions were detected in this conversation; the AI handed it to a person.</Alert>}
      <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
        <Card title="Conversation">
          <div className="space-y-3">{c.messages.map((m) => <Bubble key={m.id} m={m} />)}</div>
          {can("support", "edit") && (
            <div className="mt-5 border-t border-white/10 pt-4">
              <TextArea label="Reply as yourself" rows={3} value={text} onChange={(e) => setText(e.target.value)}
                placeholder={c.ai_paused ? "You own this conversation" : "Replying pauses the AI in this conversation"} />
              <div className="mt-2 flex justify-end"><Button onClick={reply} busy={busy === "r"} disabled={!text.trim()}>Send in Teams</Button></div>
            </div>
          )}
        </Card>
        <div className="space-y-5">
          <Card title="Conversation status">
            <KeyVals narrow items={[
              ["State", <Status value={c.status} />],
              ["AI", c.ai_paused ? "Paused (staff)" : "Answering"],
              ["Owner", c.owner?.name],
              ["First reply", sla ? secs(sla.first_reply_seconds) : "-"],
              ["Resolution", sla ? secs(sla.resolution_seconds) : "-"],
              ["Within target", sla?.within_target == null ? "-" : sla.within_target ? "Yes" : "No"],
            ]} />
            {c.escalation_reason && <p className="mt-3 flex items-start gap-1.5 text-xs text-amber-300"><AlertTriangle className="h-3.5 w-3.5 shrink-0" />{c.escalation_reason}</p>}
            {c.client && <p className="mt-3 flex items-center gap-1.5 text-xs text-emerald-300"><ShieldCheck className="h-3.5 w-3.5 shrink-0" />
              <span>Verified client: {c.client.name} (<Link className="underline" to={`/sales/customers/${c.client.customer_code}`}>{c.client.customer_name || c.client.customer_code}</Link>)</span></p>}
            {c.client && can("support", "approve") && (
              <Button variant="ghost" className="mt-3" onClick={() => setUnlinking(true)}>Unlink Teams account</Button>
            )}
          </Card>
          {c.tickets?.length > 0 && (
            <Card title="Tickets">
              <ul className="space-y-1 text-sm">{c.tickets.map((t) => <li key={t.id}><span className="font-mono text-xs">{t.number}</span> {t.subject} <Status value={t.status} /></li>)}</ul>
            </Card>
          )}
          <Card title="Audit trail">
            <ol className="max-h-80 space-y-1.5 overflow-y-auto text-xs">
              {c.timeline.map((a) => (
                <li key={a.id} className="flex gap-2"><span className="w-24 shrink-0 text-white/40">{fmtDateTime(a.at)}</span>
                  <span>{auditText(a.action)}</span><span className="text-white/40">{a.actor?.name}</span></li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
      {linking && <LinkContact conv={c} onOpenChange={setLinking} onDone={reload} />}
      {unlinking && (
        <FormDialog open onOpenChange={setUnlinking} title="Unlink this Teams account?" submitLabel="Unlink" busy={busy === "u"}
          description={`${c.client.name} will no longer be recognised from this Teams account. The AI stops sharing their records here until someone verifies the sender again.`}
          onSubmit={async () => {
            if (await run("u", () => api.post(`/support/contacts/${c.client.contact_id}/unlink-teams`), "Teams account unlinked")) { setUnlinking(false); reload(); }
          }} />
      )}
    </>
  );
}

function Tickets() {
  const { can } = useAuth();
  const [status, setStatus] = useState("open");
  const { data, loading, error } = useApi("/support/tickets", { status: status || undefined });
  return (
    <>
      <PageHeader title="Service tickets" sub="Tickets the Teams agent opened for clients. Dispatch, work orders and reports are in Service Bay." />
      <Select aria-label="Ticket status" className="mb-4 w-40" value={status} onChange={(e) => setStatus(e.target.value)}
        options={[{ value: "open", label: "Open" }, { value: "", label: "All" }]} />
      <DataTable rows={data?.items} loading={loading} error={error} empty="No tickets."
        columns={[
          { key: "number", label: "Ticket", className: "whitespace-nowrap font-mono text-xs" },
          { key: "customer_name", label: "Client" },
          { key: "subject", label: "Subject" },
          { key: "priority", label: "Priority", render: (t) => <Status value={t.priority} /> },
          { key: "status", label: "Status", render: (t) => <Status value={t.status} /> },
          { key: "created_at", label: "Opened", render: (t) => fmtDateTime(t.created_at) },
          { key: "conv", label: "", render: (t) => (
            <span className="flex gap-3 text-xs">
              {t.conversation_id && <Link className="text-jb-soft underline" to={`/support/${t.conversation_id}`}>Conversation</Link>}
              {can("service") && <Link className="text-jb-soft underline" to={`/service/tickets/${t.id}`}>Service ticket</Link>}
            </span>) },
        ]} />
    </>
  );
}

function Knowledge() {
  const { can } = useAuth();
  const { data, error, reload } = useApi("/support/knowledge");
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  const save = async () => { if (await run("s", () => api.post("/support/knowledge", f), "Saved; waiting for approval")) { setF(null); reload(); } };
  const approve = (k) => run(k, () => api.post(`/support/knowledge/${k}/approve`), "Approved; the agent can use it").then((r) => r && reload());
  return (
    <>
      <PageHeader title="Approved knowledge" sub="The only general information the Teams agent may use in answers."
        actions={can("support", "edit") && <Button onClick={() => setF({ title: "", body: "" })}>Add article</Button>} />
      <Alert>{error}</Alert>
      <div className="space-y-3">
        {data?.items.map((k) => (
          <Card key={k.id} title={k.title} actions={k.approved ? <Badge tone="green">approved</Badge>
            : <>{<Badge tone="amber">not approved</Badge>}{can("support", "approve") && <Button variant="ghost" onClick={() => approve(k.id)} busy={busy === k.id}>Approve</Button>}</>}>
            <p className="whitespace-pre-wrap text-sm text-white/75">{k.body}</p>
          </Card>
        ))}
      </div>
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="New knowledge article" busy={busy === "s"} onSubmit={save}>
          <Input label="Title" required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          <TextArea label="Content" required rows={6} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
        </FormDialog>
      )}
    </>
  );
}

export default function Support() {
  return (
    <>
      <SectionTabs tabs={[{ to: "/support", label: "Conversations", end: true }, { to: "/support/tickets", label: "Tickets" },
        { to: "/support/knowledge", label: "Knowledge" }]} />
      <Routes>
        <Route index element={<Conversations />} />
        <Route path="tickets/*" element={<Tickets />} />
        <Route path="knowledge" element={<Knowledge />} />
        <Route path=":id" element={<ConversationDetail />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}
