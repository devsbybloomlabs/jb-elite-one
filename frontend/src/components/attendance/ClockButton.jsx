/**
 * Clock in / clock out in the top bar, on every page (P14B). Shows the state at a glance: "Clock in" when not started,
 * a live "In 3h 12m" with "Clock out" while working, and the day's total once clocked out. One tap when the role needs
 * no photo; otherwise the capture sheet opens (see lib/clock.jsx).
 */
import { Link } from "react-router-dom";
import { LogIn, LogOut } from "lucide-react";
import { fmtMinutes, useClock, useClockPromptShown } from "@/lib/clock";

export default function ClockButton() {
  const { state, busy, begin, minutesIn } = useClock();
  const promptShown = useClockPromptShown();
  if (!state?.has_employee || state.status === "leave") return null;
  // the page's own clock-in prompt is on screen (Home card, /today shortcut): one clock-in prompt at a time (PLAT-3)
  if (!state.time_in && promptShown) return null;
  if (state.time_in && state.time_out) {
    return (
      <Link to="/account/work/attendance" data-testid="topbar-clock" title="You clocked out today. Open your attendance log."
        className="hidden items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold text-white/60 transition hover:bg-white/10 hover:text-white sm:flex">
        <LogOut size={14} aria-hidden /> Done today · {fmtMinutes(minutesIn)}
      </Link>
    );
  }
  if (state.time_in) {
    return (
      <button type="button" data-testid="topbar-clock" disabled={busy} onClick={() => begin("out")}
        aria-label={`Clock out. You have been clocked in ${fmtMinutes(minutesIn)}.`}
        className="flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full bg-white/[0.08] py-1.5 pl-3 pr-3.5 text-xs font-semibold text-white transition hover:bg-white/[0.14] active:scale-[0.97] disabled:opacity-60">
        <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-emerald-400 motion-reduce:animate-none" />
        <span className="hidden tabular-nums text-white/75 sm:inline" data-testid="topbar-clock-timer">Clocked in {fmtMinutes(minutesIn)}</span>
        <LogOut size={14} aria-hidden className="sm:hidden" />
        <span>{busy ? "Working" : <><span className="sm:hidden">Clock out</span><span className="hidden sm:inline">Clock out</span></>}</span>
      </button>
    );
  }
  return (
    <button type="button" data-testid="topbar-clock" disabled={busy} onClick={() => begin("in")} aria-label="Clock in"
      className="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-jb px-3 py-1.5 text-xs font-bold text-black transition active:scale-[0.97] disabled:opacity-60 sm:px-3.5">
      <LogIn size={14} aria-hidden /> {busy ? "Working" : <><span className="sm:hidden">Clock in</span><span className="hidden sm:inline">Clock in</span></>}
    </button>
  );
}
