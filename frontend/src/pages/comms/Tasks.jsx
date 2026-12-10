/**
 * Tasks with the Squadzip-style Task Score Card (P11, KPI-06): completion rate, late / on hold / abandoned, average
 * response and resolution times, plus new tasks and the not started > in progress > on hold > completed statuses.
 */
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { sendOrQueue } from "@/lib/offline";
import { useApi, usePagedApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Button, Input, PageHeader, Select } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import DataTable from "@/components/ui/DataTable";
import { CustomerPicker, FormDialog, KeyVals, Status, TextArea, label, useAction } from "@/components/biz";
import InfoTip from "@/components/ui/InfoTip";
import MovingBorder from "@/components/ui/motion/MovingBorder";
import FuseButton from "@/components/ui/motion/FuseButton";
import StatusMark from "@/components/ui/motion/StatusMark";
import { taskMark } from "@/lib/taskMark";

const STATUS_OPTS = [
  { value: "open", label: "Not started" }, { value: "in_progress", label: "In progress" }, { value: "on_hold", label: "On hold" },
  { value: "done", label: "Completed" }, { value: "abandoned", label: "Abandoned" },
];
const ACTIVE = ["open", "in_progress", "on_hold"];
// the API never sends a negative average (bad offline rows are skipped), but never show one if it did
const hrs = (h) => (h == null || h < 0 ? "–" : h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${h} h` : `${Math.round(h / 24)} d`);
/** "sales" -> "Sales", "after_sales" -> "After sales" (department and other stored keys shown as words). */
const words = (s) => { const t = label(s); return t ? t[0].toUpperCase() + t.slice(1) : "-"; };
const PRIORITY_OPTS = [{ value: "low", label: "Low" }, { value: "normal", label: "Normal" }, { value: "high", label: "High" }];
/** datetime-local value from an ISO time (local clock), and back. */
const toLocalInput = (iso) => { if (!iso) return ""; const d = new Date(iso); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16); };

function Donut({ value }) {
  const v = Math.max(0, Math.min(100, value || 0));
  const r = 42;
  const c = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 100 100" className="h-28 w-28 shrink-0" role="img" aria-label={`Completion rate ${value ?? 0}%`}>
      <circle cx="50" cy="50" r={r} fill="none" className="stroke-white/10" strokeWidth="10" />
      {v > 0 && <circle cx="50" cy="50" r={r} fill="none" stroke="#1F99DD" strokeWidth="10" strokeLinecap="round"
              strokeDasharray={`${(v / 100) * c} ${c}`} transform="rotate(-90 50 50)" />}
      <text x="50" y="55" textAnchor="middle" className="fill-white text-[20px] font-bold">{value == null ? "–" : `${Math.round(value)}%`}</text>
    </svg>
  );
}

function ScoreCard({ mine }) {
  const [days, setDays] = useState("30");
  const [more, setMore] = useState(false);  // phones: one summary line, so the list of tasks is what you see first
  const { data } = useApi("/comms/tasks/scorecard", { mine, days });
  const c = data?.counts || {};
  const rows = [["open", "Not started"], ["in_progress", "In progress"], ["done", "Completed"], ["late", "Late"], ["on_hold", "On hold"], ["abandoned", "Abandoned"]];
  return (
    <section aria-label="Task score card" className="mb-5 rounded-[20px] bg-ink-800 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-1 text-[17px] font-semibold text-white">Task score card <InfoTip label="Task score card" /></h2>
        <button type="button" data-compact aria-expanded={more} onClick={() => setMore((v) => !v)}
          className="-my-2 min-h-11 rounded-full px-2 text-[13px] font-semibold text-jb-soft md:hidden">{more ? "Hide" : "Details"}</button>
        {!more && (
          <p className="w-full text-[14px] text-white/70 md:hidden">
            <span className="font-semibold text-white">{data?.completion_rate == null ? "–" : `${Math.round(data.completion_rate)}%`}</span> completed
            {c.late ? <> · <span className="font-semibold text-amber-300">{c.late} late</span></> : null} · {(c.open ?? 0) + (c.in_progress ?? 0)} unfinished
          </p>
        )}
        <Select aria-label="Score card period" className={`w-40 ${more ? "" : "hidden md:block"}`} value={days} onChange={(e) => setDays(e.target.value)}
          options={[{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }]} />
      </div>
      <div className={`${more ? "flex" : "hidden md:flex"} mt-4 flex-wrap items-center gap-x-10 gap-y-6`}>
        <div className="flex items-center gap-4">
          <Donut value={data?.completion_rate} />
          <div className="text-[14px] text-white/65">
            <p className="flex items-center gap-1 font-semibold text-white">Completed <InfoTip label="Completed" /></p>
            <p>of the {data?.total ?? 0} tasks created in this period</p>
            <p>{data?.on_hold_rate ?? 0}% on hold</p>
            <p>{data?.abandoned_rate ?? 0}% abandoned</p>
          </div>
        </div>
        <dl className="grid grid-cols-3 gap-x-8 gap-y-4 sm:grid-cols-6">
          {rows.map(([k, l]) => (
            <div key={k}>
              <dd className={`text-[28px] font-bold leading-none tabular-nums ${k === "late" && c.late ? "text-amber-300" : "text-white"}`}>{c[k] ?? 0}</dd>
              <dt className="mt-1.5 flex items-center gap-1 text-[13px] text-white/60">{l}<InfoTip label={l} size={12} /></dt>
            </div>
          ))}
        </dl>
        <dl className="grid grid-cols-2 gap-x-8 gap-y-3 text-[14px] sm:grid-cols-4">
          {[["Average to complete", data?.avg_complete_hours], ["Average response", data?.avg_response_hours],
            ["Average resolution", data?.avg_resolution_hours], ["Average on hold", data?.avg_hold_hours]].map(([l, v]) => (
            <div key={l}><dd className="text-[17px] font-semibold text-white">{hrs(v)}</dd><dt className="flex items-center gap-1 text-white/60">{l}<InfoTip label={l} size={12} /></dt></div>
          ))}
        </dl>
      </div>
    </section>
  );
}

/** `onSaved(task)` replaces the default "Task added" toast and `onDone` (Home shows its own toast with a link). */
export function NewTask({ open, onOpenChange, onDone, onSaved }) {
  const [f, setF] = useState({ title: "", note: "", customer_code: "", due: "", start: "", status: "open" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    // P20: with no connection the task is kept on this device with the time it was written (captured_at) and sent later
    const r = await run("save", () => sendOrQueue({ label: `New task: ${f.title}`, path: "/comms/tasks", kind: "task_new", local: { title: f.title }, form: {
      title: f.title, note: f.note || null, customer_code: f.customer_code || null, status: f.status,
      due_at: f.due ? new Date(f.due).toISOString() : null, start_at: f.start ? new Date(f.start).toISOString() : null,
    } }));
    if (r?.queued) toast.message("Saved on this device. The task will be added with this time when you are back online.");
    else if (r && !onSaved) toast.success("Task added");
    if (r) { onOpenChange(false); setF({ title: "", note: "", customer_code: "", due: "", start: "", status: "open" }); if (onSaved && !r.queued) onSaved(r.data); else onDone?.(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New task" busy={busy === "save"} onSubmit={submit}>
      <Input label="Task" required value={f.title} onChange={set("title")} placeholder="e.g. Send the spares quote" />
      <Select label="Status" value={f.status} onChange={set("status")} options={STATUS_OPTS.slice(0, 2)} />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Input label="Start (optional)" type="datetime-local" value={f.start} onChange={set("start")} />
        <Input label="Due (optional)" type="datetime-local" value={f.due} onChange={set("due")} />
      </div>
      <CustomerPicker value={f.customer_code} onChange={(c) => setF({ ...f, customer_code: c.code })} />
      <TextArea label="Note (optional)" value={f.note} onChange={set("note")} />
    </FormDialog>
  );
}

/** SALES-19: any task opens here (manual ones have no message or visit behind them); active ones can be edited. */
function TaskSheet({ id, onClose, onChanged }) {
  const [t, setT] = useState(null);
  const [f, setF] = useState(null);
  const [err, setErr] = useState(null);
  const [run, busy] = useAction();
  useEffect(() => {
    let live = true;
    setT(null); setErr(null);
    if (id) api.get(`/comms/tasks/${id}`).then((r) => live && (setT(r.data), setF({ title: r.data.title || "", note: r.data.note || "",
      customer_code: r.data.customer_code || "", priority: r.data.priority || "normal", start: toLocalInput(r.data.start_at), due: toLocalInput(r.data.due_at) })))
      .catch((e) => live && setErr(e?.response?.data?.detail || "This task could not be opened."));
    return () => { live = false; };
  }, [id]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    const r = await run("edit", () => api.patch(`/comms/tasks/${id}`, {
      title: f.title, note: f.note || null, customer_code: f.customer_code || "", priority: f.priority,
      start_at: f.start ? new Date(f.start).toISOString() : null, due_at: f.due ? new Date(f.due).toISOString() : null,
    }), "Task saved");
    if (r) { onChanged(); onClose(); }
  };
  if (!id) return null;
  if (t?.can_edit && f) {
    return (
      <FormDialog open onOpenChange={(o) => !o && onClose()} title="Task" busy={busy === "edit"} onSubmit={save} submitLabel="Save changes"
        description={`${t.status_label} · owner ${t.assigned_to?.name || "-"}${t.created_at ? ` · added ${fmtDateTime(t.created_at)}` : ""}`}>
        <Input label="Task" required value={f.title} onChange={set("title")} />
        <Select label="Priority" value={f.priority} onChange={set("priority")} options={PRIORITY_OPTS} />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input label="Start (optional)" type="datetime-local" value={f.start} onChange={set("start")} />
          <Input label="Due (optional)" type="datetime-local" value={f.due} onChange={set("due")} />
        </div>
        <CustomerPicker value={f.customer_code} onChange={(c) => setF({ ...f, customer_code: c?.code || "" })} />
        <TextArea label="Note (optional)" value={f.note} onChange={set("note")} />
      </FormDialog>
    );
  }
  return (
    <AdaptiveSheet open onOpenChange={(o) => !o && onClose()} title={t?.title || "Task"}
      description={err || (t ? `${t.status_label} · owner ${t.assigned_to?.name || "-"}` : "Loading…")}>
      {t && (
        <div className="space-y-4">
          <KeyVals items={[
            ["Status", <Status value={t.status_label} />],
            ["Priority", words(t.priority)],
            ["Department", words(t.department)],
            ["Customer", t.customer_name || t.customer_code || "-"],
            ["Start", t.start_at ? fmtDateTime(t.start_at) : "-"],
            ["Due", t.due_at ? fmtDateTime(t.due_at) : "-"],
            ["Added", t.created_at ? fmtDateTime(t.created_at) : "-"],
            ...(t.done_at ? [["Completed", fmtDateTime(t.done_at)]] : []),
          ]} />
          {t.note && <p className="whitespace-pre-wrap text-sm text-white/75">{t.note}</p>}
        </div>
      )}
    </AdaptiveSheet>
  );
}

export default function Tasks() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [mine, setMine] = useState(true);
  const [status, setStatus] = useState("open");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [tick, setTick] = useState(0);
  const [sp, setSp] = useSearchParams();
  const [openId, setOpenId] = useState(() => sp.get("task"));  // ?task= (first screens link one task)
  // ?new=1 (phone Home shortcut) opens the new-task dialog straight away
  useEffect(() => {
    if (sp.get("new") !== "1") return;
    if (can("comms", "create")) setOpen(true);
    setTimeout(() => setSp((cur) => { const n = new URLSearchParams(cur); n.delete("new"); return n; }, { replace: true }), 0);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const { data, loading, error, reload, pager } = usePagedApi("/comms/tasks", { mine, status: status || undefined, q: q || undefined });
  const [run] = useAction();
  const refresh = () => { reload(); setTick((t) => t + 1); };
  const change = (t, s) => run(`s-${t.id}`, () => api.post(`/comms/tasks/${t.id}/status`, { status: s }), "Task updated").then((r) => r && refresh());
  return (
    <>
      <PageHeader title="Tasks" sub="Your tasks from email, messages, visits and colleagues."
        actions={can("comms", "create") && <MovingBorder on={data && !q && !data.items?.length}><Button onClick={() => setOpen(true)}><Plus size={15} /> New task</Button></MovingBorder>} />
      <ScoreCard mine={mine} key={tick} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Input aria-label="Search tasks" className="w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search tasks" />
        <Select aria-label="Task status" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "open", label: "Unfinished" }, { value: "not_started", label: "Not started" }, ...STATUS_OPTS.slice(1), { value: "", label: "All" }]} />
        <label className="flex items-center gap-2 text-sm text-white/70">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="accent-[#1F99DD]" /> Mine only
        </label>
      </div>
      <DataTable rows={data?.items} pager={pager} loading={loading} error={error} exportDataset="tasks" empty="No tasks."
        onRowClick={(t) => (t.message_id ? nav(`/comms/${t.message_id}`) : t.visit_id && can("field") ? nav(`/field/visits/${t.visit_id}`) : setOpenId(t.id))}
        columns={[
          // P21 H2: the status as a Status Mark in front of the title (ring, arc, check)
          { key: "title", label: "Task", render: (t) => <span className="inline-flex items-center gap-2.5"><StatusMark {...taskMark(t.status)} size={18} />{t.title}</span> },
          { key: "department", label: "Department", render: (t) => words(t.department) },
          { key: "assigned", label: "Owner", render: (t) => t.assigned_to?.name || "-" },
          { key: "priority", label: "Priority", render: (t) => <Status value={t.priority} /> },
          { key: "due_at", label: "Due", render: (t) => <span className={ACTIVE.includes(t.status) && t.due_at && new Date(t.due_at) < new Date() ? "text-amber-300" : ""}>{t.due_at ? fmtDateTime(t.due_at) : "-"}</span> },
          { key: "status", label: "Status", render: (t) => (ACTIVE.includes(t.status) && can("comms", "edit") ? (
            <span onClick={(e) => e.stopPropagation()} role="presentation">
              <Select aria-label={`Status of ${t.title}`} className="w-40" value={t.status} onChange={(e) => change(t, e.target.value)} options={STATUS_OPTS} />
            </span>
          ) : <Status value={STATUS_OPTS.find((o) => o.value === t.status)?.label || t.status} />) },
          // P21 H2: Done is a Fuse Button: the fuse burns for the Undo time, then the task is marked done
          { key: "act", label: "", render: (t) => ACTIVE.includes(t.status) && can("comms", "edit") && (
            <span onClick={(e) => e.stopPropagation()} role="presentation">
              <FuseButton label="Done" tone="ghost" cue="sent"
                onCommit={() => run(`d-${t.id}`, () => api.post(`/comms/tasks/${t.id}/done`), "Marked done").then((r) => r && refresh())} />
            </span>) },
        ]} />
      <NewTask open={open} onOpenChange={setOpen} onDone={refresh} />
      <TaskSheet id={openId} onClose={() => setOpenId(null)} onChanged={refresh} />
    </>
  );
}
