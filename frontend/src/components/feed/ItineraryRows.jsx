/**
 * Today's itinerary as checkable rows (Squadzip phone reference): a heading with the count and rows with a square
 * checkbox, the title and a small meta line. Tasks tick off in place; visits open their page. Shared by the clock-in
 * post and the profile and clock panel.
 */
import { createContext, useContext, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import StatusMark from "@/components/ui/motion/StatusMark";
import { errorText } from "@/lib/api";
import { sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";

/** Can this row be ticked here? Tasks (with task rights) and the person's own itinerary entries; visits tick by checking in. */
export const tickable = (it, canDone) => !it.done && (it.type === "entry" || (it.type === "task" && canDone));
/** "Meeting · 9:30" under a row. */
export const rowMeta = (it, hhmm) => `${it.kind_label || (it.type === "visit" ? "Visit" : "Task")}${it.at ? ` · ${hhmm(it.at)}` : ""}`;

/** Today's itinerary and a reload callback, provided by the phone Home so a clock-in post can show it. */
export const ItineraryCtx = createContext(null);
export const useItinerary = () => useContext(ItineraryCtx);

const hhmm = (iso) => (iso ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "");

/**
 * Ticking a task off (P20): goes through the outbox, so it is done on screen at once even with no connection.
 * `ticked` is the set of task ids waiting to send; `complete(task)` ticks one; `onDone` reloads once it is delivered.
 */
export function useTaskTicks(onDone) {
  const queued = usePending(["task_done", "itinerary_done"]);
  const ticked = useMemo(() => new Set(queued.filter((q) => q.status !== "failed").map((q) => q.local?.id)), [queued]);
  useSentRefresh(["task_done", "itinerary_done"], () => onDone?.());
  const nav = useNavigate();
  const complete = async (it) => {
    // P24 (FLOW-5): a task that still needs its requirements ticked or a photo can't be done from a tick; open it
    if (it.type === "task" && it.needs_more) {
      toast.message("This task needs its checklist or a photo first.");
      nav(it.link || `/comms/tasks?task=${it.id}`);
      return;
    }
    try {
      // P23: an itinerary entry ticks through its own route; a task through the task's
      const r = it.type === "entry"
        ? await sendOrQueue({ label: `Done: ${it.title}`, path: `/itinerary/${it.id}/status`, form: { status: "done" }, kind: "itinerary_done", local: { id: it.id } })
        : await sendOrQueue({ label: `Done: ${it.title}`, path: `/comms/tasks/${it.id}/done`, form: {}, kind: "task_done", local: { id: it.id } });
      if (r.queued) toast.message("Saved offline. It will be marked done with this time when you are back online.");
      else if (r.conflict) toast.message(r.conflict);
      await onDone?.();
    } catch (e) { toast.error(errorText(e)); }
  };
  return { ticked, complete };
}

/**
 * The tick box, a Status Mark (P21 H2): a dashed ring for not started, a turning arc for a task in progress, and a
 * check that draws in when it is done (`spring`: it was just ticked here, so the ring closes and the check draws).
 * A 44 px target round a 22 px mark.
 */
export function Box({ done, busy, onClick, label, spring, status }) {
  const mark = done ? "done" : status === "in_progress" || status === "on_hold" ? "running" : "pending";
  const glyph = (
    <StatusMark status={mark} size={24} strokeWidth={2.2} progress={status === "on_hold" ? 0.35 : undefined}
      label={done ? "Done" : status === "in_progress" ? "In progress" : status === "on_hold" ? "On hold" : "Not done"}
      className={`${done ? "text-jb" : ""} ${spring && done ? "jb-spring" : ""}`} />
  );
  return onClick ? (
    <button type="button" onClick={onClick} disabled={busy} aria-label={label} aria-pressed={done}
            className="-m-2.5 grid h-11 w-11 shrink-0 place-items-center rounded-full transition active:scale-90 disabled:opacity-50">
      <span aria-hidden className="pointer-events-none">{glyph}</span>
    </button>
  ) : <span className="-m-2.5 grid h-11 w-11 shrink-0 place-items-center">{glyph}</span>;
}

export default function ItineraryRows({ items: rawItems, doneCount: rawDone, onDone, canDone, heading = "today", limit = 6 }) {
  const [all, setAll] = useState(false);
  const { ticked, complete } = useTaskTicks(onDone);
  // ticked here a moment ago: shown done at once with the spring tick, and left in place until the tick has played
  const [fresh, setFresh] = useState(() => new Set());
  const tick = (it) => {
    setFresh((f) => new Set(f).add(it.id));
    setTimeout(() => setFresh((f) => { const n = new Set(f); n.delete(it.id); return n; }), 900);
    complete(it);
  };
  const items = rawItems.map((i) => (ticked.has(i.id) && i.type !== "visit" ? { ...i, done: true, waiting: true } : fresh.has(i.id) && i.type !== "visit" ? { ...i, done: true } : i));
  const settled = (i) => i.done && !fresh.has(i.id);
  const ordered = [...items.filter((i) => !settled(i)), ...items.filter(settled)];
  const shown = all ? ordered : ordered.slice(0, limit);
  const doneCount = rawDone + items.filter((i) => i.waiting).length;
  const n = items.length;
  return (
    <section aria-label="Itineraries">
      <h3 className="text-[17px] font-bold leading-snug text-white">
        {/* SALES-35: sentence case, like every other heading */}
        {heading === "completed" ? `${doneCount} of ${n} ${n === 1 ? "itinerary" : "itineraries"} done today` : `${n} ${n === 1 ? "itinerary" : "itineraries"} today`}
      </h3>
      {!n && <p className="mt-2 text-[14px] text-white/60">Nothing planned yet. <Link to="/itinerary" className="font-semibold text-jb-soft">Plan your day</Link></p>}
      <ul className="mt-3 grid gap-2">
        {shown.map((it) => (
          <li key={`${it.type}-${it.id}`} className="flex items-center gap-3 rounded-2xl bg-ink-700 px-3.5 py-3">
            {tickable(it, canDone)
              ? <Box done={false} status={it.status} onClick={() => tick(it)} label={`Mark "${it.title}" done`} />
              : <Box done={it.done} status={it.status} spring={fresh.has(it.id)} />}
            <Link to={it.link} className="min-w-0 flex-1">
              <span className={`block truncate text-[15px] font-semibold leading-snug ${it.done ? "text-white/45 line-through" : "text-white"}`}>{it.title}</span>
              <span className="block text-[12.5px] text-white/55">{rowMeta(it, hhmm)}{it.waiting && <span className="text-amber-300"> · Waiting to send</span>}</span>
            </Link>
          </li>
        ))}
      </ul>
      {ordered.length > limit && (
        <button type="button" onClick={() => setAll((a) => !a)} className="mt-2 text-[14px] font-semibold text-jb-soft active:opacity-60">
          {all ? "Show fewer" : `Show all ${ordered.length}`}
        </button>
      )}
    </section>
  );
}
