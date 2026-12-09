/**
 * The profile and clock panel on the phone (Squadzip reference in the JB brand). It slides in from the left when you tap
 * your photo: a big round picture, when you last clocked in or out, your name and position, your last known location,
 * the status line, one large clock button, and today's itinerary. The button runs the same `useClock().begin` flow as
 * the top bar, so the photo, location, privacy and office-area rules still apply.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Clock3, UserPen, X } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";
import { api, presencePhotoUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { roleLabel } from "@/lib/format";
import { fmtMinutes, useClock } from "@/lib/clock";
import PlaceButton from "@/components/PlaceButton";
import ItineraryRows from "@/components/feed/ItineraryRows";

const fmtTime = (iso) => new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso));
const fmtDay = (iso) => new Intl.DateTimeFormat("en-PH", { month: "long", day: "numeric", year: "numeric" }).format(new Date(iso));

function initials(name) {
  return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
}

/** The big round photo: today's clock-in picture when there is one, otherwise the initials. */
export function BigPhoto({ user, hasPhoto, size = 112 }) {
  const [failed, setFailed] = useState(false);
  const show = hasPhoto && !failed;
  return (
    <span style={{ width: size, height: size }} className="grid shrink-0 place-items-center overflow-hidden rounded-full bg-jb text-black ring-4 ring-ink-800">
      {show
        ? <img src={presencePhotoUrl(user?.id)} alt={`${user?.name} at clock-in`} onError={() => setFailed(true)} className="h-full w-full object-cover" />
        : user?.photo
          ? <img src={user.photo} alt={user?.name || ""} className="h-full w-full object-cover" />
          : <span aria-hidden style={{ fontSize: size * 0.36 }} className="font-extrabold">{initials(user?.name)}</span>}
    </span>
  );
}

export default function MePanel({ open, onOpenChange, home, reload, canDone }) {
  const { user } = useAuth();
  const { state: clock, busy, begin, minutesIn } = useClock();
  const [lastGeo, setLastGeo] = useState(null);
  const clk = home?.clock;
  const inNow = !!(clock?.time_in && !clock?.time_out);
  const onLeave = clock?.status === "leave";

  // last known location: today's clock-in place, else the newest of my own posts that carries one
  useEffect(() => {
    if (!open || !user?.id) return undefined;
    if (clk?.geo) { setLastGeo({ geo: clk.geo, at: clk.time_in }); return undefined; }
    let live = true;
    api.get("/activity/feed", { params: { actor: user.id, limit: 12 } })
      .then((r) => { const p = r.data.items.find((x) => x.geo?.lat != null); if (live) setLastGeo(p ? { geo: p.geo, at: p.at } : null); })
      .catch(() => {});
    return () => { live = false; };
  }, [open, user?.id, clk?.geo, clk?.time_in]);

  const when = inNow ? ["Clocked in at:", clock.time_in] : clock?.time_out ? ["Clocked out at:", clock.time_out]
    : clk?.last_time_out ? ["Clocked out at:", clk.last_time_out] : null;
  const role = (user?.role_ids || []).map(roleLabel)[0];

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="left" aria-describedby={undefined}
        className="w-[min(92vw,400px)] gap-0 overflow-y-auto border-0 bg-ink-800 p-0 text-white sm:max-w-[400px] [&>button.absolute]:hidden">
        <SheetTitle className="sr-only">Your profile and clock</SheetTitle>
        <SheetDescription className="sr-only">Clock in or out, your last known location and today's itinerary</SheetDescription>
        <div className="flex h-[88px] items-start justify-between bg-ink-600 px-3 pt-3">
          <Link to="/account" onClick={() => onOpenChange(false)} aria-label="Edit your account" className="grid h-11 w-11 place-items-center rounded-full text-white/80 active:bg-white/10"><UserPen size={22} /></Link>
          <button type="button" onClick={() => onOpenChange(false)} aria-label="Close" className="grid h-11 w-11 place-items-center rounded-full text-white/80 active:bg-white/10"><X size={22} /></button>
        </div>
        <div className="-mt-14 flex justify-center"><BigPhoto user={user} hasPhoto={!!(clock?.photo || clk?.photo) || inNow} /></div>

        <div className="px-6 pb-[calc(2rem+var(--bottom-bar-h,0px))]">
          <div className="mt-3 text-center">
            <h2 className="text-[24px] font-bold leading-tight tracking-tight text-white">{user?.name}</h2>
            {role && <p className="mt-0.5 text-[15px] text-white/70">{role}</p>}
            {user?.department && <p className="text-[14px] text-white/55">{user.department}</p>}
            <Link to="/me" onClick={() => onOpenChange(false)} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-jb-soft active:opacity-60">View Your Profile</Link>
          </div>

          {clock?.has_employee && (
            <div className="mt-2 text-center" data-testid="panel-clock-state">
              <p className="flex items-center justify-center gap-2 text-[15px] font-semibold text-white">
                {inNow && <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-emerald-400 motion-reduce:animate-none" />}
                {onLeave ? "You are on leave today" : inNow ? "You are clocked in" : clock.time_out ? "You clocked out" : "Not clocked in yet"}
              </p>
              {clock.time_in && !onLeave && (
                <p className="mt-1.5 text-[34px] font-bold leading-none tracking-tight tabular-nums text-white" data-testid="panel-clock-timer"
                   aria-label={inNow ? `Clocked in for ${fmtMinutes(minutesIn)}` : `Worked ${fmtMinutes(minutesIn)} today`}>{minutesIn < 1 ? "0m" : fmtMinutes(minutesIn)}</p>
              )}
              {when && !onLeave && (
                <p className="mt-1.5 text-[13px] leading-snug text-white/60">
                  {when[0]} <span className="font-semibold text-white/85">{fmtTime(when[1])}</span>, {fmtDay(when[1])}
                </p>
              )}
            </div>
          )}

          {clock && (
            <div className="mt-6">
              {clock.has_employee ? (
                <>
                  {!onLeave && (!clock.time_in || inNow) && (
                    <button type="button" disabled={busy} onClick={() => { onOpenChange(false); begin(inNow ? "out" : "in"); }} data-testid="panel-clock"
                      className={`mx-auto flex h-[54px] w-full max-w-[320px] items-center justify-center gap-2.5 rounded-full text-[16px] font-bold transition active:scale-[0.97] disabled:opacity-50 ${inNow ? "bg-white/[0.1] text-white" : "bg-jb text-black"}`}>
                      <Clock3 size={20} aria-hidden /> {busy ? "Working" : inNow ? "Clock out" : "Click to Clock-In"}
                    </button>
                  )}
                  <p className="mt-3 text-center text-[13px]">
                    <Link to="/me/attendance" onClick={() => onOpenChange(false)} className="inline-flex min-h-11 items-center font-semibold text-jb-soft active:opacity-60">View Attendance Log</Link>
                  </p>
                </>
              ) : (
                <p className="mx-auto max-w-[300px] rounded-2xl bg-inset p-3.5 text-center text-[13px] leading-snug text-white/65" data-testid="panel-no-employee">
                  Clock-in is for staff with an employee record. Ask HR to add you, and your clock-in button appears here.
                </p>
              )}
            </div>
          )}

          <div className="mt-5">
            <p className="text-[13px] font-semibold text-white">Last Known Location:</p>
            {lastGeo
              ? <PlaceButton variant="link" geo={lastGeo.geo} who={user?.name} when={fmtTime(lastGeo.at)} className="mt-1 block" title="Last known location" />
              : <p className="mt-1 text-[13px] text-white/55">No location saved yet. It is added when you clock in or post.</p>}
          </div>

          {home && (
            <div className="mt-7">
              <ItineraryRows items={home.itinerary} doneCount={home.itinerary_done} onDone={reload} canDone={canDone} heading="completed" limit={5} />
            </div>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
