/**
 * Itinerary (P23, SOP JBE-ADM-008 step 1): plan the day's customer visits, meetings and activities with a place, a time
 * and a description, review the list, then submit it (before clocking in). Changes after submitting are allowed and
 * shown, so managers can see what moved. Planned field visits and tasks due that day sit in the same list; they open
 * where they live. Adding, ticking and submitting work offline (the outbox keeps the time it was done).
 */
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CalendarDays, Check, MapPin, Plus, RotateCcw, SkipForward, X } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";
import { useApi } from "@/lib/useApi";
import { tabClass, TAB_ROW } from "@/lib/tabs";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { CustomerPicker, FormDialog, TextArea, useAction, useConfirm } from "@/components/biz";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { Box } from "@/components/feed/ItineraryRows";
import { useClock } from "@/lib/clock";

const KINDS = [{ value: "visit", label: "Customer visit" }, { value: "meeting", label: "Meeting" }, { value: "activity", label: "Activity" }];
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (s, n) => { const d = new Date(`${s}T00:00:00`); d.setDate(d.getDate() + n); return iso(d); };
const dayWords = (s, today) => {
  if (s === today) return "Today";
  if (s === addDays(today, 1)) return "Tomorrow";
  if (s === addDays(today, -1)) return "Yesterday";
  return new Intl.DateTimeFormat("en-PH", { weekday: "short", day: "numeric", month: "short" }).format(new Date(`${s}T00:00:00`));
};
const longDay = (s) => new Intl.DateTimeFormat("en-PH", { weekday: "long", day: "numeric", month: "long" }).format(new Date(`${s}T00:00:00`));
const hhmm = (t) => { if (!t) return ""; const [h, m] = t.split(":").map(Number); return new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(2000, 0, 1, h, m)); };
const timeOf = (isoT) => (isoT ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(isoT)) : "");
const span = (it) => (it.start ? `${hhmm(it.start)}${it.end ? ` to ${hhmm(it.end)}` : ""}` : "Any time");
const STATUS_WORDS = { done: "Done", skipped: "Skipped", cancelled: "Cancelled" };

const blank = (date) => ({ date, kind: "visit", title: "", customer_code: "", customer_name: "", location: "", start: "", end: "", description: "" });

function EntryForm({ open, onOpenChange, initial, onSaved, today, daysAhead }) {
  const [f, setF] = useState(initial);
  const [run, busy] = useAction();
  const editing = !!initial?.id;
  // a fresh form each time the sheet opens
  const [seen, setSeen] = useState(null);
  if (open && seen !== initial) { setSeen(initial); setF(initial); }
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async () => {
    if (f.kind === "visit" && !f.customer_code) { toast.error("Pick the customer you are visiting."); return; }
    if (f.kind !== "visit" && !f.title.trim()) { toast.error("Say what you will do."); return; }
    if (f.start && f.end && f.end < f.start) { toast.error("The end time is before the start time."); return; }
    const body = { date: f.date, kind: f.kind, title: f.title.trim() || null, customer_code: f.customer_code || null,
      location: f.location.trim() || null, start: f.start || null, end: f.end || null, description: f.description.trim() || null };
    if (editing) {
      const r = await run("save", () => api.patch(`/itinerary/${initial.id}`, { ...body, start: f.start || "", end: f.end || "" }), "Itinerary updated");
      if (r) { onOpenChange(false); onSaved(); }
      return;
    }
    try {
      const r = await sendOrQueue({ label: `Itinerary: ${body.title || f.customer_name || "visit"}`, path: "/itinerary", form: body,
        kind: "itinerary_add", local: { ...body, customer_name: f.customer_name } });
      toast[r.queued ? "message" : "success"](r.queued ? "Saved offline. It will be added with this time when you are back online." : "Added to your itinerary");
      onOpenChange(false); onSaved();
    } catch (e) { toast.error(errorText(e)); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} busy={busy === "save"} onSubmit={submit}
      title={editing ? "Edit itinerary item" : "Add to itinerary"} submitLabel={editing ? "Save" : "Add"}
      description="A visit, meeting or activity with where, when and what for.">
      <Select label="What" value={f.kind} onChange={set("kind")} options={KINDS} />
      <Input label="Day" type="date" required value={f.date} min={today} max={addDays(today, daysAhead)} onChange={set("date")} />
      {f.kind === "visit" && (
        <CustomerPicker value={f.customer_code} label="Customer"
          onChange={(c) => setF((x) => ({ ...x, customer_code: c.code, customer_name: c.name, location: x.location || c.name }))} />
      )}
      <Input label={f.kind === "visit" ? "Title (optional)" : "Title"} value={f.title} onChange={set("title")} maxLength={160}
        placeholder={f.kind === "visit" ? "Visit <customer> if left empty" : f.kind === "meeting" ? "e.g. Weekly sales huddle" : "e.g. Prepare quotation for Acme"} />
      <Input label="Where" value={f.location} onChange={set("location")} maxLength={200} placeholder="e.g. JB Elite Makati office, or the plant address" />
      <div className="grid grid-cols-2 gap-3">
        <Input label="From" type="time" value={f.start} onChange={set("start")} />
        <Input label="Until" type="time" value={f.end} onChange={set("end")} />
      </div>
      <TextArea label="Details" rows={3} value={f.description} onChange={set("description")} maxLength={2000}
        placeholder="Agenda, who you will meet, what you need to bring" />
    </FormDialog>
  );
}

function Row({ it, editable, onTick, onEdit, onStatus, onDelete, submitted, waiting }) {
  const own = it.source === "entry";
  const closed = it.status !== "planned";
  const changed = (it.history || []).length;
  return (
    <li className={`flex gap-3 rounded-2xl bg-ink-800 p-4 ${it.status === "cancelled" ? "opacity-60" : ""}`} data-testid="itinerary-row">
      <span className="mt-0.5">
        {own && !closed && !waiting ? <Box done={false} onClick={() => onTick(it)} label={`Mark "${it.title}" done`} />
          : <Box done={it.done || waiting} />}
      </span>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-baseline gap-x-2">
          {it.link ? <Link to={it.link} className={`text-[16px] font-semibold leading-snug hover:underline ${closed ? "text-white/55" : "text-white"} ${it.status === "cancelled" ? "line-through" : ""}`}>{it.title}</Link>
            : <span className={`text-[16px] font-semibold leading-snug ${closed ? "text-white/55" : "text-white"} ${it.status === "cancelled" ? "line-through" : ""}`}>{it.title}</span>}
          {STATUS_WORDS[it.status] && <span className="text-[13px] font-semibold text-white/55">{STATUS_WORDS[it.status]}{it.done_at ? ` ${timeOf(it.done_at)}` : ""}</span>}
          {waiting && <span className="text-[13px] text-amber-300">Waiting to send</span>}
        </p>
        <p className="mt-0.5 text-[13.5px] text-white/60">
          {it.kind_label} · {span(it)}{it.customer_name && it.kind !== "visit" ? ` · ${it.customer_name}` : ""}
          {it.source === "visit" && " · planned in Fieldwork"}{it.source === "task" && " · task"}
        </p>
        {it.location && <p className="mt-0.5 flex items-center gap-1 text-[13.5px] text-white/60"><MapPin size={13} aria-hidden /> {it.location}</p>}
        {it.description && <p className="mt-1.5 whitespace-pre-line text-[14px] leading-snug text-white/80">{it.description}</p>}
        {submitted && changed > 0 && (
          <p className="mt-1.5 text-[12.5px] text-amber-300/90">Changed after you submitted: {it.history[it.history.length - 1].what}</p>
        )}
        {own && editable && (
          <div className="mt-2 flex flex-wrap gap-1">
            {!closed && <button type="button" onClick={() => onEdit(it)} className="min-h-9 rounded-full px-3 text-[13.5px] font-semibold text-jb-soft hover:bg-white/[0.06]">Edit</button>}
            {!closed && <button type="button" onClick={() => onStatus(it, "skipped")} className="inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-[13.5px] font-semibold text-white/70 hover:bg-white/[0.06]"><SkipForward size={14} aria-hidden /> Skip</button>}
            {!closed && (submitted
              ? <button type="button" onClick={() => onStatus(it, "cancelled")} className="inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-[13.5px] font-semibold text-white/70 hover:bg-white/[0.06]"><X size={14} aria-hidden /> Cancel</button>
              : <button type="button" onClick={() => onDelete(it)} className="inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-[13.5px] font-semibold text-white/70 hover:bg-white/[0.06]"><X size={14} aria-hidden /> Remove</button>)}
            {closed && <button type="button" onClick={() => onStatus(it, "planned")} className="inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-[13.5px] font-semibold text-white/70 hover:bg-white/[0.06]"><RotateCcw size={14} aria-hidden /> Put back</button>}
          </div>
        )}
      </div>
    </li>
  );
}

function ReviewSheet({ open, onOpenChange, items, date, onSubmitted }) {
  const [busy, setBusy] = useState(false);
  const live = items.filter((i) => i.status !== "cancelled");
  const go = async () => {
    setBusy(true);
    try {
      const r = await sendOrQueue({ label: "Submit itinerary", path: `/itinerary/days/${date}/submit`, form: {}, kind: "itinerary_submit", local: { date } });
      toast[r.queued ? "message" : "success"](r.queued ? "Saved offline. Your itinerary will be submitted with this time when you are back online." : "Itinerary submitted");
      onOpenChange(false); onSubmitted();
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  return (
    <AdaptiveSheet open={open} onOpenChange={onOpenChange} title="Review your day" description={`${longDay(date)}: check each item has the right place and time, then submit.`}
      footer={(
        <div className="flex flex-col gap-2">
          <Button type="button" onClick={go} busy={busy} className="h-12 w-full text-[16px]" data-testid="itinerary-submit-confirm">Submit itinerary</Button>
          <Button type="button" variant="ghost" onClick={() => onOpenChange(false)} className="w-full">Keep editing</Button>
        </div>
      )}>
      <ol className="grid gap-2 pb-4">
        {live.map((it) => (
          <li key={`${it.source}-${it.id}`} className="rounded-xl bg-inset p-3">
            <p className="text-[15px] font-semibold text-white">{it.title}</p>
            <p className="text-[13.5px] text-white/65">{it.kind_label} · {span(it)}</p>
            <p className={`text-[13.5px] ${it.location || it.kind === "visit" ? "text-white/65" : "text-amber-300"}`}>
              {it.location || (it.kind === "visit" ? it.customer_name : "No place given. Add one if it is outside the office.")}
            </p>
          </li>
        ))}
      </ol>
    </AdaptiveSheet>
  );
}

export default function Itinerary() {
  const [params, setParams] = useSearchParams();
  const [form, setForm] = useState(null);
  const [review, setReview] = useState(false);
  const [confirmUi, confirm] = useConfirm();
  const date = params.get("date") || "";
  const { data, error, reload } = useApi("/itinerary", date ? { date } : undefined);
  const clock = useClock();
  useSentRefresh(["itinerary_add", "itinerary_done", "itinerary_status", "itinerary_submit"], reload);
  const today = data?.today || iso(new Date());
  const day = data?.date || date || today;
  const pendingAdds = usePending("itinerary_add").filter((p) => p.status !== "failed" && p.local?.date === day);
  const pendingTicks = new Set(usePending(["itinerary_done", "itinerary_status"]).filter((p) => p.status !== "failed").map((p) => p.local?.id));
  const pendingSubmit = usePending("itinerary_submit").some((p) => p.status !== "failed" && p.local?.date === day);
  const items = useMemo(() => [
    ...(data?.items || []),
    ...pendingAdds.map((p) => ({ id: p.id, source: "pending", kind: p.local.kind, kind_label: KINDS.find((k) => k.value === p.local.kind)?.label,
      title: p.local.title || `Visit ${p.local.customer_name || ""}`.trim(), location: p.local.location, start: p.local.start, end: p.local.end,
      description: p.local.description, status: "planned", waiting: true })),
  ], [data, pendingAdds]);
  const editable = data?.editable;
  const submitted = !!data?.submitted_at || pendingSubmit;
  const go = (d) => setParams(d === today ? {} : { date: d }, { replace: true });
  const strip = [-1, 0, 1, 2, 3, 4, 5, 6].map((n) => addDays(today, n));

  const tick = async (it) => {
    try {
      const r = await sendOrQueue({ label: `Done: ${it.title}`, path: `/itinerary/${it.id}/status`, form: { status: "done" }, kind: "itinerary_done", local: { id: it.id } });
      if (r.queued) toast.message("Saved offline. It will be ticked with this time when you are back online.");
      reload();
    } catch (e) { toast.error(errorText(e)); }
  };
  const status = async (it, s) => {
    const send = async () => {
      try {
        const r = await sendOrQueue({ label: `${s === "planned" ? "Put back" : s}: ${it.title}`, path: `/itinerary/${it.id}/status`, form: { status: s }, kind: "itinerary_status", local: { id: it.id, status: s } });
        if (r.queued) toast.message("Saved offline. It will update when you are back online.");
        reload();
      } catch (e) { toast.error(errorText(e)); }
    };
    if (s === "cancelled") confirm({ title: `Cancel "${it.title}"?`, text: it.visit_id ? "The planned customer visit is cancelled too. The change shows on your submitted itinerary." : "The change shows on your submitted itinerary.", action: "Cancel it", keep: "Keep it" }, send);
    else send();
  };
  const remove = (it) => confirm({ title: `Remove "${it.title}"?`, text: it.visit_id ? "The planned customer visit is removed too." : undefined, action: "Remove", keep: "Keep it" },
    async () => { try { await api.delete(`/itinerary/${it.id}`); reload(); } catch (e) { toast.error(errorText(e)); } });

  const notClockedIn = day === today && clock.state?.has_employee && !clock.state?.time_in;
  const live = items.filter((i) => i.status !== "cancelled");
  return (
    <div className="mx-auto max-w-[860px] pb-16">
      <PageHeader title="Itinerary" info="itinerary"
        sub="Plan your visits, meetings and activities for the day, review them, then submit before you clock in."
        actions={editable && <Button onClick={() => setForm(blank(day))} data-testid="itinerary-add"><Plus size={16} aria-hidden /> Add</Button>} />
      <div className={TAB_ROW} role="tablist" aria-label="Day">
        {strip.map((d) => (
          <button key={d} type="button" role="tab" aria-selected={d === day} onClick={() => go(d)} className={tabClass(d === day)}>{dayWords(d, today)}</button>
        ))}
        <label className="relative inline-flex items-center">
          <span className="sr-only">Pick a day</span>
          <CalendarDays size={16} aria-hidden className="pointer-events-none absolute left-3 text-white/60" />
          <input type="date" value={day} onChange={(e) => e.target.value && go(e.target.value)} max={addDays(today, data?.days_ahead || 60)}
            className="h-10 rounded-full bg-inset pl-9 pr-3 text-[14px] text-white outline-none focus:ring-2 focus:ring-jb" aria-label="Pick a day" />
        </label>
      </div>
      {error && <Alert>{error}</Alert>}

      <section className="mb-5 flex flex-wrap items-center gap-3 rounded-2xl bg-ink-800 p-4" aria-label="Plan status">
        <div className="min-w-0 flex-1">
          <p className="text-[18px] font-semibold text-white">{longDay(day)}</p>
          <p className="text-[14px] text-white/65" data-testid="itinerary-state">
            {submitted ? <><Check size={14} className="mr-1 inline text-jb" aria-hidden />{data?.submitted_at ? `Submitted at ${timeOf(data.submitted_at)}` : "Submitted, waiting to send"}{data?.updated_after_submit ? `, changed ${data.updated_after_submit} time${data.updated_after_submit === 1 ? "" : "s"} since` : ""}</>
              : !data ? "Loading your day"
              : !editable ? "This day has passed. You can still tick or skip what you did."
                : live.length ? `${live.length} item${live.length === 1 ? "" : "s"}, not submitted yet` : "Nothing planned yet"}
            {data && ` · ${data.done} of ${data.total} done`}
          </p>
        </div>
        {editable && !submitted && live.length > 0 && <Button onClick={() => setReview(true)} data-testid="itinerary-review">Review and submit</Button>}
        {submitted && notClockedIn && <Button variant="ghost" onClick={() => clock.begin("in")}>Clock in</Button>}
      </section>

      {data && !items.length && (
        <div className="rounded-2xl bg-ink-800 p-6 text-center">
          <p className="text-[16px] font-semibold text-white">{editable ? "Plan your day" : "Nothing was planned"}</p>
          {editable && <p className="mt-1 text-[14px] text-white/65">Add your customer visits, meetings and other work for {dayWords(day, today).toLowerCase()}, with where and when.</p>}
          {editable && <Button className="mt-4" onClick={() => setForm(blank(day))}><Plus size={16} aria-hidden /> Add the first item</Button>}
        </div>
      )}
      <ul className="grid gap-2">
        {items.map((it) => (
          <Row key={`${it.source}-${it.id}`} it={it} editable={editable} submitted={submitted} waiting={it.waiting || pendingTicks.has(it.id)}
            onTick={tick} onStatus={status} onDelete={remove}
            onEdit={(x) => setForm({ id: x.id, date: day, kind: x.kind, title: x.title || "", customer_code: x.customer_code || "", customer_name: x.customer_name || "", location: x.location || "", start: x.start || "", end: x.end || "", description: x.description || "" })} />
        ))}
      </ul>
      {form && <EntryForm open={!!form} onOpenChange={(o) => !o && setForm(null)} initial={form} onSaved={reload} today={today} daysAhead={data?.days_ahead || 60} />}
      <ReviewSheet open={review} onOpenChange={setReview} items={items} date={day} onSubmitted={() => { reload(); clock.reload(); }} />
      {confirmUi}
    </div>
  );
}
