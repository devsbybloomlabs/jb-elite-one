/**
 * The cards at the very top of Home that are about today rather than the feed (P18B), in one mount for the desktop and
 * phone layouts: the AI morning brief, the office clock-in hint (shown on the feed clock card) and the "Allow notifications" ask.
 */
import { useEffect, useState } from "react";
import { BellRing } from "lucide-react";
import { api } from "@/lib/api";
import { geoPermission, locateChecked } from "@/lib/geo";
import { useClock } from "@/lib/clock";
import { useWebPush } from "@/lib/webpush";
import MorningBrief from "@/pages/home/MorningBrief";

const RECHECK_MS = 10 * 60 * 1000;

// The office the person is standing in (or null), shared with the feed clock card so Home shows one clock-in card.
let officeNow = null;
const officeSubs = new Set();
const setOffice = (f) => { officeNow = f; officeSubs.forEach((fn) => fn(f)); };
export function useOfficeFence() {
  const [f, setF] = useState(officeNow);
  useEffect(() => { officeSubs.add(setF); return () => officeSubs.delete(setF); }, []);
  return f;
}

/** Inside one of the company's geofences, in work hours, not clocked in: tell the feed clock card which office. */
function OfficeWatcher() {
  const { state } = useClock();
  const waiting = !!state?.has_employee && !state.time_in && state.status !== "leave";

  useEffect(() => {
    if (!waiting) { setOffice(null); return undefined; }
    let live = true;
    const look = async () => {
      if (document.visibilityState !== "visible" || (await geoPermission()) !== "granted") return;  // never ask for location just to look
      try {
        const g = await locateChecked({ highAccuracy: false });
        const { data } = await api.post("/geofences/check", g);
        if (live) setOffice(data.inside && data.work_hours && data.fence ? data.fence : null);
      } catch { if (live) setOffice(null); }
    };
    look();
    const t = setInterval(look, RECHECK_MS);
    document.addEventListener("visibilitychange", look);
    return () => { live = false; clearInterval(t); document.removeEventListener("visibilitychange", look); };
  }, [waiting]);
  return null;
}

/** Asks once, at a good moment, to allow notifications. On iPhone it says to install the app first. */
function NotifyCard({ hasReason }) {
  const { ready, needsInstall, enable, later } = useWebPush(hasReason);
  const [done, setDone] = useState(false);
  if (!ready || done) return null;
  return (
    <section aria-label="Allow notifications" data-testid="notify-card" className="rounded-[20px] bg-ink-800 p-4">
      <div className="flex items-start gap-3">
        <span aria-hidden className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-jb/15 text-jb-soft"><BellRing size={16} /></span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] font-bold leading-tight text-white">Get a nudge when something needs you</h2>
          <p className="mt-1 text-[14px] leading-snug text-white/65">
            {needsInstall
              ? "On iPhone and iPad, notifications work once JB Elite One is on your Home Screen. Tap Share, then Add to Home Screen, and open it from there."
              : "Approvals, assignments, mentions and reminders can reach you even when the app is closed."}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {!needsInstall && (
              <button type="button" onClick={async () => { if ((await enable()) !== "default") setDone(true); }} data-testid="notify-allow"
                      className="h-11 rounded-full bg-jb px-5 text-[15px] font-bold text-black transition active:scale-[0.97]">Allow notifications</button>
            )}
            <button type="button" onClick={later} className="h-11 rounded-full px-4 text-[14px] font-semibold text-white/65 transition hover:text-white">Not now</button>
          </div>
        </div>
      </div>
    </section>
  );
}

export default function DayCards({ hasReason = false, className = "" }) {
  return (
    <div className={`grid gap-3 empty:hidden ${className}`}>
      <MorningBrief />
      <OfficeWatcher />
      <NotifyCard hasReason={hasReason} />
    </div>
  );
}
