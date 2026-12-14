/**
 * The clock card at the top of the Home feed (P17B). Not clocked in today: one clear card with one button. Clocked in:
 * a compact row with the running time and "Clock out". Clocked out: a quiet "Done for today" row with the times.
 * On leave or no employee record: nothing, so the feed starts at the composer. Every tap goes through `useClock().begin`, so photo, location, privacy and office-area
 * rules all apply.
 */
import { Link } from "react-router-dom";
import { CheckCircle2, Clock3, Loader2, LogOut } from "lucide-react";
import { fmtMinutes, useClock, useClockPromptRef } from "@/lib/clock";
import { StateTick } from "@/components/ui";
import SlideCommit from "@/components/ui/motion/SlideCommit";
import { useOfficeFence } from "@/pages/home/DayCards";
import { fmtTime } from "@/lib/format";

const hhmm = fmtTime;

export default function ClockFeedCard({ className = "" }) {
  const { state, busy, done, begin, minutesIn } = useClock();
  const office = useOfficeFence();  // standing in an office or site area: say so on this one card
  const seen = useClockPromptRef();  // while this card is on screen the top-bar Clock in steps aside (PLAT-3)
  if (!state?.has_employee || state.status === "leave") return null;
  if (state.time_out) {  // done for the day: say so, so the card never just vanishes and leaves people looking for it
    return (
      <section aria-label="Clocked out" data-testid="feed-clock-done" data-tour="feed-clock"
        className={`flex min-h-14 items-center gap-3 rounded-2xl bg-ink-800 py-2 pl-4 pr-2 ${className}`}>
        {done === "out" ? <span aria-hidden className="shrink-0 text-emerald-400"><StateTick size={18} /></span>
          : <CheckCircle2 size={18} aria-hidden className="shrink-0 text-emerald-400" />}
        <p className="min-w-0 flex-1 truncate text-[15px] text-white">
          <span className="font-semibold">Done for today</span>{" "}
          <span className="tabular-nums text-white/70">{state.time_in ? `${hhmm(state.time_in)} to ` : "out at "}{hhmm(state.time_out)}</span>
          {state.pending && <span className="text-amber-300"> · Waiting to send</span>}
        </p>
        <Link to="/account/work/attendance" className="inline-flex h-11 shrink-0 items-center rounded-full px-4 text-[14px] font-semibold text-jb-soft">Log</Link>
      </section>
    );
  }
  if (state.time_in) {
    return (
      <section aria-label="Clocked in" data-testid="feed-clock-row" data-tour="feed-clock"
        className={`flex min-h-14 items-center gap-3 rounded-2xl bg-ink-800 py-2 pl-4 pr-2 ${className}`}>
        {/* the success tick for a moment after clocking in, then the live dot */}
        {done === "in" ? <span aria-hidden className="shrink-0 text-emerald-400"><StateTick size={18} /></span>
          : <span aria-hidden className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full bg-emerald-400 motion-reduce:animate-none" />}
        <p className="min-w-0 flex-1 truncate text-[15px] text-white">
          <span className="font-semibold">Clocked in</span>{" "}
          <span className="tabular-nums text-white/70">{minutesIn < 1 ? "just now" : fmtMinutes(minutesIn)}<span className="hidden min-[400px]:inline"> · since {hhmm(state.time_in)}</span></span>
          {state.pending && <span className="text-amber-300"> · Waiting to send</span>}
        </p>
        <button type="button" disabled={busy} onClick={() => begin("out")} data-testid="feed-clock-out"
          className="inline-flex h-11 shrink-0 items-center gap-1.5 rounded-full bg-white/[0.1] px-4 text-[14px] font-semibold text-white transition active:scale-[0.97] disabled:opacity-50">
          {busy ? <Loader2 size={15} aria-hidden className="animate-spin" /> : <LogOut size={15} aria-hidden />} {busy ? "Working" : "Clock out"}
        </button>
      </section>
    );
  }
  return (
    <section ref={seen} aria-label="Clock in" data-testid="feed-clock-card" data-tour="feed-clock"
      className={`flex flex-col gap-3 rounded-[20px] bg-ink-800 p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6 sm:py-3.5 sm:pl-5 sm:pr-3.5 ${className}`}>
      {/* phone: the words, then a full-width button; wider: the words on the left, the button on the right */}
      <div className="min-w-0">
        <p className="text-[17px] font-bold leading-tight tracking-tight text-white">{office ? `You're at ${office.name}` : "You have not clocked in today"}</p>
        <p className="mt-1 text-[14px] leading-snug text-white/65">
          {office ? "You have not clocked in yet. " : ""}{state.photo_required ? "Start your day with a photo and your location." : "One tap starts your day."}
        </p>
      </div>
      {/* a tap clocks in; on a phone the knob can also be slid across (SlideCommit) */}
      <SlideCommit disabled={busy} onCommit={() => begin("in")} data-testid="feed-clock-in" knobClassName="bg-black/10"
        icon={busy ? <Loader2 size={20} aria-hidden className="animate-spin" /> : <Clock3 size={20} aria-hidden />}
        className="flex h-[52px] w-full shrink-0 items-center justify-center rounded-full bg-jb text-[16px] font-bold text-black transition active:scale-[0.98] disabled:opacity-50 sm:w-60">
        {busy ? "Working" : "Clock in"}
      </SlideCommit>
    </section>
  );
}
