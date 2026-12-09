/**
 * Today's itinerary as checkable rows (Squadzip phone reference): a heading with the count and rows with a square
 * checkbox, the title and a small meta line. Tasks tick off in place; visits open their page. Shared by the clock-in
 * post and the profile and clock panel.
 */
import { createContext, useContext, useState } from "react";
import { Link } from "react-router-dom";
import { Check } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";

/** Today's itinerary and a reload callback, provided by the phone Home so a clock-in post can show it. */
export const ItineraryCtx = createContext(null);
export const useItinerary = () => useContext(ItineraryCtx);

const hhmm = (iso) => (iso ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "");

export function Box({ done, busy, onClick, label }) {
  const cls = `grid h-[22px] w-[22px] shrink-0 place-items-center rounded-md transition active:scale-90 ${done ? "bg-jb text-black" : "bg-white/[0.08] text-transparent"}`;
  return onClick ? (
    <button type="button" onClick={onClick} disabled={busy} aria-label={label} aria-pressed={done} className={cls}><Check size={14} strokeWidth={3} /></button>
  ) : (
    <span role="img" aria-label={done ? "Done" : "Not done"} className={cls}><Check size={14} strokeWidth={3} /></span>
  );
}

export default function ItineraryRows({ items, doneCount, onDone, canDone, heading = "today", limit = 6 }) {
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(null);
  const ordered = [...items.filter((i) => !i.done), ...items.filter((i) => i.done)];
  const shown = all ? ordered : ordered.slice(0, limit);
  const complete = async (it) => {
    setBusy(it.id);
    try { await api.post(`/comms/tasks/${it.id}/done`); await onDone?.(); } catch (e) { toast.error(errorText(e)); } finally { setBusy(null); }
  };
  const n = items.length;
  return (
    <section aria-label="Itineraries">
      <h3 className="text-[17px] font-bold leading-snug text-white">
        {heading === "completed" ? `${doneCount}/${n} Itineraries Completed Today` : `${n} ${n === 1 ? "Itinerary" : "Itineraries"} Today`}
      </h3>
      {!n && <p className="mt-2 text-[14px] text-white/60">No visits or tasks due today.</p>}
      <ul className="mt-3 grid gap-2">
        {shown.map((it) => (
          <li key={`${it.type}-${it.id}`} className="flex items-center gap-3 rounded-2xl bg-ink-700 px-3.5 py-3">
            {it.type === "task" && !it.done && canDone
              ? <Box done={false} busy={busy === it.id} onClick={() => complete(it)} label={`Mark "${it.title}" done`} />
              : <Box done={it.done} />}
            <Link to={it.link} className="min-w-0 flex-1">
              <span className={`block truncate text-[15px] font-semibold leading-snug ${it.done ? "text-white/45 line-through" : "text-white"}`}>{it.title}</span>
              <span className="block text-[12.5px] text-white/55">{it.type === "visit" ? "Visit" : "Task"}{it.at ? ` · ${hhmm(it.at)}` : ""}</span>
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
