import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, BookOpen, Bot, CalendarPlus, Pencil, RefreshCw, UserCheck } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, plural, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Empty, Input, PageHeader, Select } from "@/components/ui";
import { Card, FormDialog, KeyVals, Status, TextArea, label, useAction } from "@/components/biz";
import { PRIORITY_OPTIONS, Priority, SlaChip, TRANSITIONS, fmtDay, listOf, localInput, useIsManager, woType } from "./common";
import Timeline from "@/components/ui/motion/Timeline";

const ACTION_LABEL = {
  triaged: "Mark triaged", assigned: "Back to assigned", in_progress: "Start work", on_hold: "Put on hold",
  resolved: "Resolve", closed: "Close", cancelled: "Cancel ticket",
};
const DISPATCHABLE = ["open", "triaged", "assigned", "on_hold"];

/** SVC-02 / AI-03: suggested steps, likely causes, similar fixes and manuals, plus the false-urgency check. */
function AiCard({ t, reload, canRun }) {
  const [run, busy] = useAction();
  const ai = t.ai || {};
  const fu = ai.false_urgency;
  const rerun = () => run("ai", () => api.post(`/service/tickets/${t.id}/troubleshoot`), "Suggestions refreshed").then((r) => r && reload());
  const has = ai.steps?.length || ai.likely_causes?.length || ai.similar?.length || ai.manuals?.length;
  return (
    <Card title={<span className="flex items-center gap-2"><Bot size={18} className="text-jb" /> AI troubleshooting</span>}
      actions={canRun && <Button variant="ghost" busy={busy === "ai"} onClick={rerun}><RefreshCw size={14} /> {has ? "Re-run" : "Suggest steps"}</Button>}>
      {fu?.flag && (
        <div role="status" className="mb-4 flex gap-3 rounded-xl border border-amber-400/30 bg-amber-400/10 p-3 text-sm text-amber-100">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-300" />
          <div className="min-w-0">
            <p className="font-semibold text-amber-200">Possible false urgency</p>
            <p className="mt-0.5 text-amber-100/80">{fu.reason}</p>
            <p className="mt-1 text-xs text-amber-100/70">
              Review: <span className="font-semibold">{label(fu.status || "pending")}</span>
              {fu.status === "approved" && " (priority lowered to normal)"}
              {fu.review_id && <> · <Link className="underline" to="/ai/reviews">Open AI reviews</Link></>}
            </p>
          </div>
        </div>
      )}
      {!has && <p className="text-sm text-white/55">No suggestions yet.{canRun ? " Run the assistant to get troubleshooting steps." : ""}</p>}
      {ai.likely_causes?.length > 0 && (
        <div className="mb-4">
          <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-white/55">Likely causes</h3>
          <ul className="flex flex-wrap gap-2">{ai.likely_causes.map((c) => <li key={c} className="rounded-full bg-white/5 px-3 py-1 text-xs text-white/80">{c}</li>)}</ul>
        </div>
      )}
      {ai.steps?.length > 0 && (
        <div className="mb-4">
          <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-white/55">Suggested steps</h3>
          <ol className="space-y-2 text-sm">
            {ai.steps.map((s, i) => (
              <li key={i} className="flex gap-3 rounded-xl bg-ink-900 p-3">
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-jb/15 text-xs font-bold text-jb-soft">{i + 1}</span>
                <div className="min-w-0"><p className="text-white/90">{s.step || s}</p>{s.why && <p className="mt-0.5 text-xs text-white/55">{s.why}</p>}</div>
              </li>
            ))}
          </ol>
        </div>
      )}
      {ai.similar?.length > 0 && (
        <div className="mb-4">
          <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-white/55">Similar past tickets</h3>
          <ul className="space-y-2 text-sm">
            {ai.similar.map((s) => (
              <li key={s.id || s.number}>
                <Link to={`/service/tickets/${s.id}`} className="font-semibold text-jb-soft hover:underline">{s.number}</Link>
                <span className="text-white/70"> {s.subject}</span>
                {s.resolution && <p className="text-xs text-white/50">Fixed by: {s.resolution}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {ai.manuals?.length > 0 && (
        <div>
          <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-white/55">Manuals and notes</h3>
          <ul className="space-y-1 text-sm">{ai.manuals.map((m) => <li key={m.id || m.title} className="flex items-center gap-2 text-white/80"><BookOpen size={14} className="text-white/55" /> {m.title}</li>)}</ul>
        </div>
      )}
      {ai.at && <p className="mt-4 text-xs text-white/55">Suggested {timeAgo(ai.at)}. Check before acting; the engineer decides.</p>}
    </Card>
  );
}

/** SVC-03: ranked engineers; assigning anyone but the top available one needs a reason. */
function DispatchCard({ t, reload, onAssigned }) {
  const { data, error, reload: reloadD } = useApi(`/service/tickets/${t.id}/dispatch`);
  const [run, busy] = useAction();
  const [override, setOverride] = useState(null);
  const [reason, setReason] = useState("");
  const cands = data?.candidates || [];
  const top = cands.find((c) => c.available);
  const assign = async (c, why) => {
    const r = await run(`a-${c.user_id}`, () => api.post(`/service/tickets/${t.id}/assign`, { engineer_id: c.user_id, override_reason: why || null }),
      `Assigned to ${c.name}`);
    if (r) { setOverride(null); setReason(""); reload(); reloadD(); onAssigned?.(c.user_id); }  // SVC-08: scheduling opens straight after
  };
  const pick = (c) => (!top || c.user_id !== top.user_id ? setOverride(c) : assign(c));
  return (
    <Card title="Dispatch" actions={data?.required_skill && <span className="text-xs text-white/50">Needs: {data.required_skill}</span>}>
      <Alert>{error}</Alert>
      {data && !cands.length && <Empty>No engineers in this company.</Empty>}
      {t.assigned_to && <p className="mb-2 text-sm text-white/80">Assigned to <span className="font-semibold text-white">{t.assigned_to.name}</span>. Pick someone else below to reassign.</p>}
      <ul className="space-y-2">
        {cands.map((c, i) => {
          const current = t.assigned_to?.id === c.user_id;
          return (
            <li key={c.user_id} className={`rounded-xl p-3 ${i === 0 && c.available ? "bg-jb/10 ring-1 ring-jb/30" : "bg-ink-900"}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold">{c.name} {top?.user_id === c.user_id && <Badge tone="blue">best match</Badge>}</p>
                  <p className="mt-0.5 text-xs text-white/55">
                    {c.skill ? `${c.skill}${c.skill_level != null ? ` L${c.skill_level}` : ""}` : "No matching skill"}
                    {c.distance_km != null && ` · ${Math.round(c.distance_km)} km`} · {c.open_jobs} open job(s)
                    {c.score != null && ` · score ${Math.round(c.score * 100)}`}
                  </p>
                  {c.certifications?.length > 0 && <p className="text-xs text-white/55">Certified: {c.certifications.map((x) => x.name || x).join(", ")}</p>}
                  {c.reasons?.length > 0 && <ul className="mt-1 list-disc pl-4 text-xs text-white/55">{c.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
                </div>
                <div className="flex items-center gap-2">
                  {!c.available && !current && <Badge tone={c.on_leave ? "blue" : "amber"}>{c.on_leave ? "On leave" : "Absent today"}</Badge>}
                  {c.available && c.at_limit && !current && <Badge tone="amber">Busy</Badge>}
                  {current ? <Badge tone="green">assigned</Badge> : (
                    <Button variant={top?.user_id === c.user_id ? "primary" : "ghost"} className="px-3 py-1.5 text-xs" busy={busy === `a-${c.user_id}`}
                      onClick={() => pick(c)} aria-label={`Assign ${c.name}`}><UserCheck size={14} /> Assign</Button>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      {data?.hidden_other_company > 0 && <p className="mt-2 text-xs text-white/55">{plural(data.hidden_other_company, "engineer")} from other companies {data.hidden_other_company === 1 ? "is" : "are"} not listed.</p>}
      <FormDialog open={!!override} onOpenChange={(o) => !o && setOverride(null)} title={`Assign ${override?.name}?`}
        description={top ? `${top.name} is the best available match. Say why you are choosing someone else; it is kept in the audit log.` : "Nobody is available right now. Give a reason to assign this engineer anyway; it is kept in the audit log."}
        submitLabel="Assign anyway" busy={busy === `a-${override?.user_id}`} onSubmit={() => assign(override, reason)}>
        <Input label="Reason" required minLength={5} value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder="e.g. Customer asked for the engineer who installed the machine" />
      </FormDialog>
    </Card>
  );
}

/** SVC-05: book the visit for the assigned engineer. */
export function ScheduleWo({ open, onOpenChange, ticket, onDone, defaultEngineer }) {
  const { data: engs } = useApi(open ? "/service/engineers" : null);
  // SVC-09: the SLA deadline still open on this ticket (the response one until someone has responded)
  const dueIso = ticket && (ticket.first_response_at ? ticket.sla?.resolution_due_at : (ticket.sla?.response_due_at || ticket.sla?.resolution_due_at));
  const blank = () => {
    // tomorrow 9:00, unless the SLA is due sooner: then the next full hour inside working hours (OPS-13: never 4:00 AM;
    // before 8:00 it is 8:00 today, from 18:00 it is 8:00 tomorrow; the SLA warning below says if that is too late)
    const start = new Date(); start.setDate(start.getDate() + 1); start.setHours(9, 0, 0, 0);
    if (dueIso && new Date(dueIso) < start && new Date(dueIso) > new Date()) {
      start.setTime(Date.now()); start.setHours(start.getHours() + 1, 0, 0, 0);
      if (start.getHours() < 8) start.setHours(8, 0, 0, 0);
      else if (start.getHours() >= 18) { start.setDate(start.getDate() + 1); start.setHours(8, 0, 0, 0); }
    }
    const end = new Date(start); end.setHours(start.getHours() + 3);
    return { type: ticket?.source === "pm" ? "pm" : "repair", engineer_id: defaultEngineer || ticket?.assigned_to?.id || "",
      scheduled_start: localInput(start), scheduled_end: localInput(end), notes: "" };
  };
  const [f, setF] = useState(blank);
  useEffect(() => { if (open) setF(blank()); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const list = listOf(engs).filter((e) => !ticket?.company_id || e.company_id === ticket.company_id);
  // SVC-09: warn about an SLA already missed by the start time, and about the engineer's other visits in the window
  const { data: theirs } = useApi(open && f.engineer_id ? "/service/work-orders" : null, { engineer_id: f.engineer_id, open: true, limit: 200 });
  const s0 = new Date(f.scheduled_start), e0 = new Date(f.scheduled_end);
  const clashes = listOf(theirs).filter((w) => new Date(w.scheduled_start) < e0 && new Date(w.scheduled_end) > s0);
  const late = dueIso && s0 > new Date(dueIso);
  const eng = list.find((e) => e.user_id === f.engineer_id);
  const submit = async () => {
    const r = await run("wo", () => api.post("/service/work-orders", {
      ticket_id: ticket.id, type: f.type, engineer_id: f.engineer_id, notes: f.notes || null,
      scheduled_start: new Date(f.scheduled_start).toISOString(), scheduled_end: new Date(f.scheduled_end).toISOString(),
    }), (res) => `Work order ${res.data.number} scheduled`);
    if (r) { onOpenChange(false); onDone?.(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Schedule work order" busy={busy === "wo"} onSubmit={submit}
      submitLabel="Schedule" description="The engineer sees it under My jobs and checks in on site with GPS and a photo.">
      <div className="grid grid-cols-2 gap-3">
        <Select label="Type" value={f.type} onChange={set("type")} options={[{ value: "repair", label: "Repair" }, { value: "pm", label: "Preventive maintenance" }, { value: "install", label: "Installation" }]} />
        <Select label="Engineer" value={f.engineer_id} onChange={set("engineer_id")} placeholder="Choose"
          options={list.map((e) => ({ value: e.user_id, label: `${e.name}${e.status && e.status !== "available" ? ` (${label(e.status)})` : ""}` }))} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Start" type="datetime-local" required value={f.scheduled_start} onChange={(e) => {
          // moving the start carries the end along so the visit keeps its length
          const ns = new Date(e.target.value), os = new Date(f.scheduled_start), oe = new Date(f.scheduled_end);
          const len = oe - os;
          setF({ ...f, scheduled_start: e.target.value, scheduled_end: !isNaN(ns) && len > 0 ? localInput(new Date(ns.getTime() + len)) : f.scheduled_end });
        }} />
        <Input label="End" type="datetime-local" required value={f.scheduled_end} onChange={set("scheduled_end")} />
      </div>
      {late && <Alert kind="warning">This start is after the SLA deadline ({fmtDateTime(dueIso)}). Pick an earlier slot or expect a breach.</Alert>}
      {clashes.length > 0 && <Alert kind="warning">{eng?.name || "The engineer"} already has {plural(clashes.length, "visit")} in this window: {clashes.slice(0, 3).map((w) => `${w.number} at ${fmtDateTime(w.scheduled_start)}`).join(", ")}.</Alert>}
      <TextArea label="Notes for the engineer" rows={3} value={f.notes} onChange={set("notes")} />
    </FormDialog>
  );
}

function EditTicket({ open, onOpenChange, t, onDone }) {
  const [f, setF] = useState({});
  useEffect(() => { if (open) setF({ priority: t.priority, subject: t.subject, description: t.description || "" }); }, [open, t]);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const r = await run("edit", () => api.patch(`/service/tickets/${t.id}`, f), "Ticket updated");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title={`Edit ${t.number}`} busy={busy === "edit"} onSubmit={submit}
      description="Changing the priority recomputes the SLA deadlines.">
      <Select label="Priority" value={f.priority} onChange={set("priority")} options={PRIORITY_OPTIONS} />
      <Input label="Subject" required value={f.subject || ""} onChange={set("subject")} />
      <TextArea label="Description" rows={4} value={f.description || ""} onChange={set("description")} />
    </FormDialog>
  );
}

function Notes({ t, reload, canWrite }) {
  const [text, setText] = useState("");
  const [share, setShare] = useState(false);  // P25 (FLOW2-11): the customer sees shared notes in the portal
  const [run, busy] = useAction();
  const add = async () => {
    const r = await run("note", () => api.post(`/service/tickets/${t.id}/notes`, { text, public: share }), share ? "Reply shared with the customer" : "Note added");
    if (r) { setText(""); setShare(false); reload(); }
  };
  const notes = [...(t.notes || [])].reverse();
  return (
    <Card title="Notes">
      {canWrite && (
        <form onSubmit={(e) => { e.preventDefault(); add(); }} className="mb-4 space-y-2">
          <TextArea label="Add a note" rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder="Update for the team, or a reply to the customer" />
          <label className="flex items-center gap-2 text-sm text-white/75">
            <input type="checkbox" className="accent-jb" checked={share} onChange={(e) => setShare(e.target.checked)} /> Share with the customer in the portal
          </label>
          <Button type="submit" variant="ghost" disabled={text.trim().length < 2} busy={busy === "note"}>{share ? "Send reply" : "Add note"}</Button>
        </form>
      )}
      {!notes.length && <p className="text-sm text-white/55">No notes yet.</p>}
      <ul className="space-y-3 text-sm">
        {notes.map((n, i) => (
          <li key={`${n.at}-${i}`} className="rounded-xl bg-ink-900 p-3">
            <p className="whitespace-pre-wrap text-white/85">{n.text}</p>
            <p className="mt-1 text-xs text-white/55">{n.by?.name}{n.from_customer ? " (customer)" : n.public ? " · shared with the customer" : ""} · {fmtDateTime(n.at)}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function TicketDetail() {
  const { id } = useParams();
  const { user, can } = useAuth();
  const manager = useIsManager();
  const { data: t, error, reload } = useApi(`/service/tickets/${id}`);
  const [run, busy] = useAction();
  const [move, setMove] = useState(null);
  const [note, setNote] = useState("");
  const [editing, setEditing] = useState(false);
  const [scheduling, setScheduling] = useState(false);
  const [schedEng, setSchedEng] = useState("");
  if (error) return <><Alert>{error}</Alert><Link to="/service" className="mt-3 inline-block text-sm text-jb-soft hover:underline">Back to tickets</Link></>;
  if (!t) return null;
  const mine = t.assigned_to?.id === user?.id;
  const canEdit = can("service", "edit"); // ticket edit/status routes need service:edit, also for managers
  const canAct = (manager || mine) && canEdit;
  const reopen = ["resolved", "closed"].includes(t.status);
  const nexts = (TRANSITIONS[t.status] || []).filter((s) => s !== "assigned" || t.assigned_to)
    .filter((s) => manager || !["cancelled", "triaged"].includes(s))
    .filter((s) => s !== "triaged" || !t.assigned_to);  // once someone is assigned, "Mark triaged" is a step back
  const doMove = async () => {
    const r = await run("move", () => api.post(`/service/tickets/${t.id}/status`, { status: move, note: note || null }),
      `Ticket ${move === "in_progress" && reopen ? "reopened" : label(move)}`);
    if (r) { setMove(null); setNote(""); reload(); }
  };
  const m = t.machine || {};
  const c = t.contract;
  return (
    <>
      <PageHeader
        title={<span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="font-mono text-lg text-white/50">{t.number}</span> {t.subject}</span>}
        sub={`${t.customer_name} · opened ${fmtDateTime(t.created_at)} via ${t.source}`}
        actions={<>
          <Link to={manager ? "/service" : "/service/my"}><Button variant="ghost">Back</Button></Link>
          {manager && canEdit && <Button variant="ghost" onClick={() => setEditing(true)}><Pencil size={14} /> Edit</Button>}
          {canAct && nexts.map((s) => (
            <Button key={s} variant={s === "cancelled" ? "danger" : s === "resolved" || s === "in_progress" ? "primary" : "ghost"}
              onClick={() => setMove(s)}>{s === "in_progress" && reopen ? "Reopen" : ACTION_LABEL[s] || label(s)}</Button>
          ))}
        </>} />
      <div className="-mt-2 mb-5 flex flex-wrap items-center gap-2">
        <Status value={t.status} /><Priority value={t.priority} /><SlaChip ticket={t} />
      </div>
      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <div className="min-w-0 space-y-5">
          {t.description && <Card title="Problem"><p className="whitespace-pre-wrap text-sm leading-relaxed text-white/80">{t.description}</p></Card>}
          <AiCard t={t} reload={reload} canRun={canEdit} />
          {manager && DISPATCHABLE.includes(t.status) && <DispatchCard t={t} reload={reload} onAssigned={(eid) => { if (can("service", "create")) { setSchedEng(eid); setScheduling(true); } }} />}
          <Card title="Work orders" actions={canAct && t.assigned_to && !["resolved", "closed", "cancelled"].includes(t.status) && manager && can("service", "create") &&
            <Button variant="ghost" onClick={() => setScheduling(true)}><CalendarPlus size={14} /> Schedule work order</Button>}>
            {!t.work_orders?.length && <p className="text-sm text-white/55">{t.assigned_to ? "No work orders yet." : "Assign an engineer first, then schedule a work order."}</p>}
            <ul className="divide-y divide-white/[0.05] text-sm">
              {(t.work_orders || []).map((w) => (
                <li key={w.id}>
                  <Link to={`/service/work-orders/${w.id}`} className="flex flex-wrap items-center gap-2 py-2.5 hover:text-white">
                    <span className="font-mono text-xs">{w.number}</span><span className="text-white/70">{woType(w.type)}</span>
                    <span className="min-w-0 flex-1 truncate text-white/55">{w.engineer?.name} · {fmtDateTime(w.scheduled_start)}</span>
                    <Status value={w.status} />
                  </Link>
                </li>
              ))}
            </ul>
            {t.reports?.length > 0 && <>
              <h3 className="mb-1 mt-4 text-xs font-semibold uppercase tracking-wide text-white/55">After-work reports</h3>
              <ul className="divide-y divide-white/[0.05] text-sm">
                {t.reports.map((r) => (
                  <li key={r.id}>
                    <Link to={`/service/work-orders/${r.work_order_id}`} className="flex flex-wrap items-center gap-2 py-2.5 hover:text-white">
                      <span className="font-mono text-xs">{r.number}</span>
                      <span className="min-w-0 flex-1 truncate text-white/70">{r.summary || r.findings || r.engineer?.name}</span>
                      {r.severity && <Status value={r.severity} />}
                      <Badge tone={r.fixed ? "green" : "amber"}>{r.fixed ? "fixed" : "follow up"}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            </>}
          </Card>
          <Notes t={t} reload={reload} canWrite={canAct} />
        </div>
        <div className="min-w-0 space-y-5">
          <Card title="Ticket">
            <KeyVals narrow items={[
              ["Engineer", t.assigned_to?.name || "Unassigned"],
              ["Customer", t.customer_name],
              ["Company", t.company_id],
              ["Response due", fmtDateTime(t.sla?.response_due_at) || null],
              ["Resolution due", fmtDateTime(t.sla?.resolution_due_at) || null],
              ["First response", t.first_response_at ? fmtDateTime(t.first_response_at) : "Waiting"],
              t.resolved_at && ["Resolved", fmtDateTime(t.resolved_at)],
              t.reopen_count > 0 && ["Reopened", plural(t.reopen_count, "time")],
              t.first_time_fix != null && ["First-time fix", t.first_time_fix ? "Yes" : "No"],
            ]} />
          </Card>
          <Card title="Machine">
            {t.serial_no || m.serial_no ? (
              <KeyVals narrow items={[
                ["Serial", m.serial_no || t.serial_no], ["Model", m.model],
                m.installed_at && ["Installed", fmtDay(m.installed_at)], m.install_date && ["Installed", fmtDay(m.install_date)],
                m.warranty_end && ["Warranty to", fmtDay(m.warranty_end)], m.site && ["Site", m.site],
              ]} />
            ) : <p className="text-sm text-white/55">Not linked to a machine.</p>}
          </Card>
          <Card title="Contract">
            {c ? (
              <KeyVals narrow items={[["Number", c.number], ["Tier", c.tier], ["Valid", `${fmtDay(c.start)} to ${fmtDay(c.end)}`], ["Status", <Status value={c.status} />]]} />
            ) : <p className="text-sm text-white/55">No active service contract. Work is billable.</p>}
          </Card>
          <Card title="Machine history">
            {!t.history?.length && <p className="text-sm text-white/55">No earlier tickets on this machine.</p>}
            <Timeline dense className="text-sm" items={(t.history || []).map((h) => ({
              key: h.id, tone: ["resolved", "closed"].includes(h.status) ? "green" : "blue",
              content: (
                <div className="rounded-xl bg-ink-900 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <Link to={`/service/tickets/${h.id}`} className="font-mono text-xs text-jb-soft hover:underline">{h.number}</Link>
                    <Status value={h.status} />
                  </div>
                  <p className="mt-1 text-white/80">{h.subject}</p>
                  {h.resolution && <p className="mt-0.5 text-xs text-white/50">{h.resolution}</p>}
                  <p className="mt-0.5 text-xs text-white/55">{fmtDateTime(h.created_at)}</p>
                </div>
              ),
            }))} />
          </Card>
        </div>
      </div>
      <FormDialog open={!!move} onOpenChange={(o) => !o && setMove(null)} busy={busy === "move"} onSubmit={doMove}
        title={move === "in_progress" && reopen ? `Reopen ${t.number}?` : `${ACTION_LABEL[move] || label(move)}: ${t.number}`}
        submitLabel={move === "in_progress" && reopen ? "Reopen" : "Confirm"}
        description={reopen && move === "in_progress" ? "Reopening counts against the first-time fix rate." : undefined}>
        <TextArea label="Note (optional)" rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </FormDialog>
      <EditTicket open={editing} onOpenChange={setEditing} t={t} onDone={reload} />
      <ScheduleWo open={scheduling} onOpenChange={setScheduling} ticket={t} defaultEngineer={schedEng} onDone={reload} />
    </>
  );
}
