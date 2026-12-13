/**
 * One task (SALES-19, P23 SOP JBE-ADM-008 step 3): its details and requirements, the checklist to tick, photos and
 * documents, a progress update (status plus remarks), Complete (refused until the requirements are ticked and, when the
 * task asks for one, a photo is attached), and the history of updates. "Edit details" opens the form for title, dates,
 * customer, priority, requirements and the photo rule.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Check, FileText, RotateCcw, Paperclip, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, errorText, getMediaToken, API } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { Button, Input, Select } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { CustomerPicker, FormDialog, KeyVals, Status, TextArea, label, useAction, useConfirm } from "@/components/biz";

const STATUS_OPTS = [
  { value: "open", label: "Not started" }, { value: "in_progress", label: "In progress" }, { value: "on_hold", label: "On hold" },
  { value: "abandoned", label: "Abandoned" },
];
const PRIORITY_OPTS = [{ value: "low", label: "Low" }, { value: "normal", label: "Normal" }, { value: "high", label: "High" }];
const STATUS_WORDS = { open: "Not started", in_progress: "In progress", on_hold: "On hold", done: "Completed", abandoned: "Abandoned" };
const words = (s) => { const t = label(s); return t ? t[0].toUpperCase() + t.slice(1) : "-"; };
const toLocalInput = (iso) => { if (!iso) return ""; const d = new Date(iso); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16); };
const fileHref = (tid, fid) => `${API}/comms/tasks/${tid}/files/${fid}?token=${encodeURIComponent(getMediaToken())}`;
const lines = (s) => s.split("\n").map((x) => x.trim()).filter(Boolean);

/** What still stands between this task and Completed (mirrors the server's check). */
export function missingForDone(t) {
  const left = (t?.requirements || []).filter((r) => !r.done).length;
  const miss = [];
  if (left) miss.push(`tick ${left} requirement${left === 1 ? "" : "s"}`);
  if (t?.needs_photo && !(t.files || []).some((f) => (f.content_type || "").startsWith("image/"))) miss.push("attach a photo");
  return miss;
}

function EditDetails({ t, onClose, onSaved }) {
  const [f, setF] = useState(() => ({ title: t.title || "", note: t.note || "", customer_code: t.customer_code || "", priority: t.priority || "normal",
    start: toLocalInput(t.start_at), due: toLocalInput(t.due_at), requirements: (t.requirements || []).map((r) => r.text).join("\n"), needs_photo: !!t.needs_photo }));
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    const r = await run("edit", () => api.patch(`/comms/tasks/${t.id}`, {
      title: f.title, note: f.note || null, customer_code: f.customer_code || "", priority: f.priority,
      start_at: f.start ? new Date(f.start).toISOString() : null, due_at: f.due ? new Date(f.due).toISOString() : null,
      requirements: lines(f.requirements), needs_photo: f.needs_photo,
    }), "Task saved");
    if (r) { onSaved(); onClose(); }
  };
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} title="Edit task" busy={busy === "edit"} onSubmit={save} submitLabel="Save changes">
      <Input label="Task" required value={f.title} onChange={set("title")} />
      <Select label="Priority" value={f.priority} onChange={set("priority")} options={PRIORITY_OPTS} />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Input label="Start (optional)" type="datetime-local" value={f.start} onChange={set("start")} />
        <Input label="Due (optional)" type="datetime-local" value={f.due} onChange={set("due")} />
      </div>
      <CustomerPicker value={f.customer_code} onChange={(c) => setF({ ...f, customer_code: c?.code || "" })} />
      <TextArea label="Note (optional)" value={f.note} onChange={set("note")} />
      <RequirementsFields f={f} setF={setF} />
    </FormDialog>
  );
}

/** The requirements lines and the photo rule, shared by New task and Edit task. */
export function RequirementsFields({ f, setF }) {
  return (
    <>
      <TextArea label="Requirements (optional, one per line)" rows={3} value={f.requirements} onChange={(e) => setF({ ...f, requirements: e.target.value })}
        placeholder={"e.g. Check the socket\nRun the test program"} />
      <label className="flex min-h-11 items-center gap-2 text-[14px] text-white/80">
        <input type="checkbox" checked={f.needs_photo} onChange={(e) => setF({ ...f, needs_photo: e.target.checked })} className="h-5 w-5 accent-jb" />
        A photo is needed to complete it
      </label>
    </>
  );
}

export default function TaskSheet({ id, onClose, onChanged }) {
  const [t, setT] = useState(null);
  const [err, setErr] = useState(null);
  const [editing, setEditing] = useState(false);
  const [status, setStatus] = useState("");
  const [remarks, setRemarks] = useState("");
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const fileRef = useRef(null);
  const load = useCallback(async () => {
    try { const r = await api.get(`/comms/tasks/${id}`); setT(r.data); setStatus(r.data.status); } catch (e) { setErr(errorText(e) || "This task could not be opened."); }
  }, [id]);
  useEffect(() => { setT(null); setErr(null); setRemarks(""); if (id) load(); }, [id, load]);
  if (!id) return null;
  if (editing && t) return <EditDetails t={t} onClose={() => setEditing(false)} onSaved={() => { load(); onChanged(); }} />;

  const can = !!t?.can_edit;
  const miss = missingForDone(t);
  const tickReq = (r) => run(`r-${r.id}`, () => api.post(`/comms/tasks/${id}/requirements/${r.id}`, { done: !r.done })).then((x) => x && setT(x.data));
  const upload = async (list) => {
    if (!list?.length) return;
    const fd = new FormData();
    [...list].forEach((f) => fd.append("files", f));
    const r = await run("files", () => api.post(`/comms/tasks/${id}/files`, fd), `${list.length === 1 ? "File" : "Files"} attached`);
    if (r) setT(r.data);
  };
  const removeFile = (f) => ask({ title: `Remove ${f.name}?`, action: "Remove", hold: true },
    () => run(`x-${f.id}`, () => api.delete(`/comms/tasks/${id}/files/${f.id}`)).then((x) => x && setT(x.data)));
  const saveUpdate = async () => {
    const changed = status !== t.status;
    if (!changed && !remarks.trim()) { toast.error("Change the status or write a remark."); return; }
    const r = await run("update", () => (changed ? api.post(`/comms/tasks/${id}/status`, { status, remarks: remarks.trim() || null })
      : api.post(`/comms/tasks/${id}/remarks`, { remarks: remarks.trim() })), "Update saved");
    if (r) { setRemarks(""); await load(); onChanged(); }
  };
  const closed = t?.status === "done" || t?.status === "abandoned";
  const reopen = async () => {
    const r = await run("reopen", () => api.post(`/comms/tasks/${id}/reopen`, {}), "Task reopened. It is Not started again.");
    if (r) { await load(); onChanged(); }
  };
  const complete = async () => {
    const r = await run("done", () => api.post(`/comms/tasks/${id}/done`, { remarks: remarks.trim() || null }), "Task completed");
    if (r) { onChanged(); onClose(); }
  };

  return (
    <>
    {confirmUi}
    <AdaptiveSheet open onOpenChange={(o) => !o && onClose()} title={t?.title || "Task"}
      description={err || (t ? `${STATUS_WORDS[t.status] || t.status_label} · owner ${t.assigned_to?.name || "-"}` : "Loading")}
      footer={t?.can_reopen && closed ? (
        <Button type="button" variant="ghost" onClick={reopen} busy={busy === "reopen"} className="h-12 w-full text-[16px]" data-testid="task-reopen">
          <RotateCcw size={17} aria-hidden /> Reopen task
        </Button>
      ) : can && (
        <div className="flex flex-col gap-2">
          <Button type="button" onClick={complete} busy={busy === "done"} disabled={miss.length > 0} className="h-12 w-full text-[16px]" data-testid="task-complete">
            <Check size={17} aria-hidden /> Mark completed
          </Button>
          {miss.length > 0 && <p className="text-center text-[13px] text-amber-300" data-testid="task-missing">Before completing: {miss.join(" and ")}.</p>}
        </div>
      )}>
      {t && (
        <div className="space-y-5 pb-4">
          <KeyVals items={[
            ["Status", <Status value={STATUS_WORDS[t.status] || t.status_label} />],
            ["Priority", words(t.priority)],
            ["Customer", t.customer_name || t.customer_code || "-"],
            ["Due", t.due_at ? fmtDateTime(t.due_at) : "-"],
            ...(t.done_at ? [["Completed", fmtDateTime(t.done_at)]] : []),
          ]} />
          {t.note && <p className="whitespace-pre-wrap text-[14px] text-white/80">{t.note}</p>}
          {can && <button type="button" onClick={() => setEditing(true)} className="hit-44 -mt-2 min-h-9 text-[14px] font-semibold text-jb-soft hover:underline">Edit details</button>}

          {(t.requirements || []).length > 0 && (
            <section aria-label="Requirements">
              <h3 className="mb-2 text-[15px] font-semibold text-white">Requirements <span className="font-normal text-white/55">{t.requirements.filter((r) => r.done).length} of {t.requirements.length}</span></h3>
              <ul className="grid gap-1.5">
                {t.requirements.map((r) => (
                  <li key={r.id}>
                    <label className="flex min-h-11 items-center gap-3 rounded-xl bg-inset px-3 py-2 text-[14.5px] text-white">
                      <input type="checkbox" checked={!!r.done} disabled={!can || busy === `r-${r.id}`} onChange={() => tickReq(r)} className="h-5 w-5 accent-jb" />
                      <span className={r.done ? "text-white/55 line-through" : ""}>{r.text}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section aria-label="Photos and documents">
            <h3 className="mb-2 flex items-center gap-2 text-[15px] font-semibold text-white">
              Photos and documents {t.needs_photo && <span className="text-[12.5px] font-normal text-white/55">a photo is needed</span>}
            </h3>
            {(t.files || []).length === 0 && <p className="text-[13.5px] text-white/55">Nothing attached yet.</p>}
            <ul className="flex flex-wrap gap-2">
              {(t.files || []).map((f) => (
                <li key={f.id} className="relative">
                  <a href={fileHref(id, f.id)} target="_blank" rel="noreferrer" className="block">
                    {(f.content_type || "").startsWith("image/")
                      ? <img src={fileHref(id, f.id)} alt={f.name || "Attachment"} className="h-20 w-20 rounded-xl object-cover" />
                      : <span className="flex h-20 w-28 flex-col items-center justify-center gap-1 rounded-xl bg-inset px-2 text-center text-[12px] text-white/75"><FileText size={18} aria-hidden /><span className="line-clamp-2">{f.name}</span></span>}
                  </a>
                  {can && <button type="button" onClick={() => removeFile(f)} aria-label={`Remove ${f.name}`} className="absolute -right-2 -top-2 grid h-8 w-8 place-items-center rounded-full bg-ink-700 text-white/75 after:absolute after:-inset-2 after:content-[''] hover:text-white"><Trash2 size={14} aria-hidden /></button>}
                </li>
              ))}
            </ul>
            {can && (
              <>
                <Button type="button" variant="ghost" className="mt-2" busy={busy === "files"} onClick={() => fileRef.current?.click()}><Paperclip size={15} aria-hidden /> Attach photo or file</Button>
                <input ref={fileRef} type="file" multiple hidden accept="image/*,application/pdf" data-testid="task-file" onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
              </>
            )}
          </section>

          {can && (
            <section aria-label="Update" className="space-y-3">
              <h3 className="text-[15px] font-semibold text-white">Update</h3>
              <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)} options={STATUS_OPTS} />
              <TextArea label="Remarks" rows={3} value={remarks} onChange={(e) => setRemarks(e.target.value)} maxLength={2000}
                placeholder="What was done, what is next, anything blocking" />
              <Button type="button" variant="ghost" onClick={saveUpdate} busy={busy === "update"} data-testid="task-save-update">Save update</Button>
            </section>
          )}

          {(t.history || []).length > 0 && (
            <section aria-label="History">
              <h3 className="mb-2 text-[15px] font-semibold text-white">History</h3>
              <ol className="grid gap-2">
                {[...t.history].reverse().map((h, i) => (
                  <li key={i} className="rounded-xl bg-inset px-3 py-2 text-[13.5px]">
                    <p className="text-white/60">{fmtDateTime(h.at)} · {h.by?.name}{h.status ? ` · ${STATUS_WORDS[h.status] || h.status}` : ""}</p>
                    {h.remarks && <p className="mt-0.5 whitespace-pre-wrap text-white/85">{h.remarks}</p>}
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>
      )}
    </AdaptiveSheet>
    </>
  );
}
