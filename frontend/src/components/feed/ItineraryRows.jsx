/**
 * Today's itinerary as checkable rows (Squadzip phone reference): a heading with the count and rows with a square
 * checkbox, the title and a small meta line. Tasks tick off in place; visits open their page. Shared by the clock-in
 * post and the profile and clock panel.
 */
import { createContext, useContext, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Check } from "lucide-react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";

/** Today's itinerary and a reload callback, provided by the phone Home so a clock-in post can show it. */
export const ItineraryCtx = createContext(null);
export const useItinerary = () => useContext(ItineraryCtx);

const hhmm = (iso) => (iso ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "");

/**
 * Ticking a task off (P20): goes through the outbox, so it is done on screen at once even with no connection.
 * `ticked` is the set of task ids waiting to send; `complete(task)` ticks one; `onDone` reloads once it is delivered.
 */
export function useTaskTicks(onDone) {
  const queued = usePending("task_done");
  const ticked = useMemo(() => new Set(queued.filter((q) => q.status !== "failed").map((q) => q.local?.id)), [queued]);
  useSentRefresh("task_done", () => onDone?.());
  const complete = async (it) => {
    try {
      const r = await sendOrQueue({ label: `Done: ${it.title}`, path: `/comms/tasks/${it.id}/done`, form: {}, kind: "task_done", local: { id: it.id } });
      if (r.queued) toast.message("Saved offline. It will be marked done with this time when you are back online.");
      else if (r.conflict) toast.message(r.conflict);
      await onDone?.();
    } catch (e) { toast.error(errorText(e)); }
  };
  return { ticked, complete };
}

export function Box({ done, busy, onClick, label }) {
  const cls = `grid h-[22px] w-[22px] shrink-0 place-items-center rounded-md transition active:scale-90 ${done ? "bg-jb text-black" : "bg-white/[0.08] text-transparent"}`;
  return onClick ? (
    <button type="button" onClick={onClick} disabled={busy} aria-label={label} aria-pressed={done} className={cls}><Check size={14} strokeWidth={3} /></button>
  ) : (
    <span role="img" aria-label={done ? "Done" : "Not done"} className={cls}><Check size={14} strokeWidth={3} /></span>
  );
}

export default function ItineraryRows({ items: rawItems, doneCount: rawDone, onDone, canDone, heading = "today", limit = 6 }) {
  const [all, setAll] = useState(false);
  const { ticked, complete } = useTaskTicks(onDone);
  const items = rawItems.map((i) => (ticked.has(i.id) && i.type === "task" ? { ...i, done: true, waiting: true } : i));
  const ordered = [...items.filter((i) => !i.done), ...items.filter((i) => i.done)];
  const shown = all ? ordered : ordered.slice(0, limit);
  const doneCount = rawDone + items.filter((i) => i.waiting).length;
  const n = items.length;
  return (
    <section aria-label="Itineraries">
      <h3 className="text-[17px] font-bold leading-snug text-white">
        {/* SALES-35: sentence case, like every other heading */}
        {heading === "completed" ? `${doneCount} of ${n} ${n === 1 ? "itinerary" : "itineraries"} done today` : `${n} ${n === 1 ? "itinerary" : "itineraries"} today`}
      </h3>
      {!n && <p className="mt-2 text-[14px] text-white/60">No visits or tasks due today.</p>}
      <ul className="mt-3 grid gap-2">
        {shown.map((it) => (
          <li key={`${it.type}-${it.id}`} className="flex items-center gap-3 rounded-2xl bg-ink-700 px-3.5 py-3">
            {it.type === "task" && !it.done && canDone
              ? <Box done={false} onClick={() => complete(it)} label={`Mark "${it.title}" done`} />
              : <Box done={it.done} />}
            <Link to={it.link} className="min-w-0 flex-1">
              <span className={`block truncate text-[15px] font-semibold leading-snug ${it.done ? "text-white/45 line-through" : "text-white"}`}>{it.title}</span>
              <span className="block text-[12.5px] text-white/55">{it.type === "visit" ? "Visit" : "Task"}{it.at ? ` · ${hhmm(it.at)}` : ""}{it.waiting && <span className="text-amber-300"> · Waiting to send</span>}</span>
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
