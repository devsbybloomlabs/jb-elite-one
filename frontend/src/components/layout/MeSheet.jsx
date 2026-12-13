/**
 * The one Me sheet (P19A). Every way in opens this same sheet: the bottom bar's Me tab, the phone top bar avatar, the
 * name and photo at the top right on a computer, and the profile row in the sidebar. It replaces the old Me panel (clock)
 * and account card (shortcuts). Phones get a bottom sheet with space left at the top and swipe-down to close; a computer
 * gets a floating panel on the right. Top to bottom: who you are (and Account settings), the clock, today, shortcuts,
 * appearance, sign out. Mounted once in the shell (`MeHost`); anything else just calls `openMe()`.
 */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, Briefcase, Bug, ChevronRight, ChevronsUpDown, Clock3, Compass, Download, LifeBuoy, LogOut, MapPin, Monitor, Moon, ReceiptText, Rocket, Sparkles, Sun } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";
import Avatar from "@/components/layout/Avatar";
import { openAce } from "@/components/layout/AceLauncher";
import PlaceButton from "@/components/PlaceButton";
import ItineraryRows from "@/components/feed/ItineraryRows";
import { usePhone } from "@/components/feed/phone";
import { api, presencePhotoUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { brandName } from "@/lib/brand";
import { fmtMinutes, useClock } from "@/lib/clock";
import { roleLabel } from "@/lib/format";
import { promptInstall, reopenInstall, useInstall } from "@/lib/install";
import { useTheme } from "@/lib/theme";
import { useTour } from "@/lib/tour";
import { openOnboarding } from "@/lib/arrival";
import { useUnread } from "@/lib/unread";
import { useApi } from "@/lib/useApi";
import { unsentCount } from "@/lib/offline";
import { useConfirm } from "@/components/biz";

/** Open the Me sheet from anywhere. `openMyDay` and `openAccount` are the older names, kept so other code keeps working. */
export const openMe = () => window.dispatchEvent(new Event("jb:open-me"));
export const openMyDay = openMe;
export const openAccount = openMe;

const THEMES = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "Auto", icon: Monitor },
];

const fmtTime = (iso) => new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso));
const rolesOf = (user) => (user?.role_ids || []).map(roleLabel).join(", ");

const rowCls = "group flex min-h-12 lg:min-h-10 w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-[15px] font-medium text-white/90 transition-colors hover:bg-white/[0.06] active:scale-[0.985] active:bg-white/[0.09]";

function Chip({ icon: Icon }) {
  return <span aria-hidden className="grid h-8 w-8 shrink-0 place-items-center rounded-[10px] bg-jb/15 text-jb-soft"><Icon size={17} strokeWidth={2.1} /></span>;
}

function Group({ children, label }) {
  return <div role="group" aria-label={label} className="flex flex-col gap-px rounded-2xl bg-white/[0.045] p-1">{children}</div>;
}

function Row({ icon, children, to, onClick, trailing, danger, ...rest }) {
  const body = (
    <>
      <Chip icon={icon} />
      <span className={`min-w-0 flex-1 truncate ${danger ? "text-red-300" : ""}`}>{children}</span>
      {trailing}
      {!danger && !trailing && <ChevronRight size={15} className="shrink-0 text-white/25 transition-transform group-hover:translate-x-0.5" aria-hidden />}
    </>
  );
  if (to) return <Link to={to} onClick={onClick} className={rowCls} {...rest}>{body}</Link>;
  return <button type="button" onClick={onClick} className={rowCls} {...rest}>{body}</button>;
}

const Count = ({ n }) => (n > 0
  ? <span className="grid min-w-[20px] place-items-center rounded-full bg-jb px-1.5 text-[11px] font-bold leading-5 text-black">{n > 99 ? "99+" : n}</span>
  : null);

/** Name, role and the way to Account settings. */
function Header({ onDone }) {
  const { user } = useAuth();
  return (
    <Link to="/account/settings" onClick={onDone} data-testid="account-settings-link"
          className="group flex items-center gap-3.5 rounded-2xl bg-white/[0.045] p-3.5 transition-colors hover:bg-white/[0.07] active:scale-[0.985]">
      <Avatar user={user} size={60} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[19px] font-bold leading-tight">{user?.name}</span>
        <span className="mt-0.5 block truncate text-[14px] text-white/55">{rolesOf(user)}{user?.department ? ` · ${user.department}` : ""}</span>
        <span className="mt-1 block text-[14px] font-semibold text-jb-soft">My account</span>
      </span>
      <ChevronRight size={18} className="shrink-0 text-white/25 transition-transform group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}

/** State, timer and the one big button. The button runs the same `begin` flow as the top bar. */
function ClockCard({ onDone }) {
  const { user } = useAuth();
  const { state: clock, busy, begin, minutesIn } = useClock();
  const [proofBroken, setProofBroken] = useState(false);
  if (!clock) return <div aria-hidden className="h-[132px] animate-pulse rounded-2xl bg-white/[0.045] motion-reduce:animate-none" />;
  if (!clock.has_employee) {
    return (
      <p data-testid="panel-no-employee" className="rounded-2xl bg-white/[0.045] p-4 text-[14px] leading-snug text-white/65">
        Clock-in is for staff with an employee record. Ask HR to add you, and your clock-in button appears here.
      </p>
    );
  }
  const inNow = !!(clock.time_in && !clock.time_out);
  const onLeave = clock.status === "leave";
  const label = onLeave ? "On leave today" : inNow ? "Clocked in" : clock.time_out ? "Clocked out" : "Not clocked in yet";
  const since = onLeave ? null : inNow ? `Since ${fmtTime(clock.time_in)}` : clock.time_out ? `Out at ${fmtTime(clock.time_out)}` : null;
  const canAct = !onLeave && (!clock.time_in || inNow);
  return (
    <section aria-label="Clock" data-testid="panel-clock-state" className="rounded-2xl bg-white/[0.045] p-4">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-[14px] font-semibold text-white/70">
            {inNow && <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-emerald-400 motion-reduce:animate-none" />}
            {label}
          </p>
          {clock.time_in && !onLeave && (
            <p data-testid="panel-clock-timer" className="mt-1 text-[34px] font-bold leading-none tracking-tight tabular-nums text-white"
               aria-label={inNow ? `Clocked in for ${fmtMinutes(minutesIn)}` : `Worked ${fmtMinutes(minutesIn)} today`}>
              {minutesIn < 1 ? "0m" : fmtMinutes(minutesIn)}
            </p>
          )}
          {since && <p className="mt-1.5 text-[13px] text-white/55">{since}{clock.pending && <span className="text-amber-300"> · Waiting to send</span>}</p>}
        </div>
        {clock.photo && !proofBroken && (
          <img src={presencePhotoUrl(user?.id)} alt="Proof taken when you clocked in" onError={() => setProofBroken(true)}
               className="h-14 w-14 shrink-0 rounded-2xl bg-white/10 object-cover" />
        )}
      </div>
      {canAct && (
        <button type="button" disabled={busy} data-testid="panel-clock" onClick={() => { onDone(); begin(inNow ? "out" : "in"); }}
                className={`mt-4 flex h-[52px] lg:h-12 w-full items-center justify-center gap-2.5 rounded-full text-[16px] font-bold transition active:scale-[0.97] disabled:opacity-50 ${inNow ? "bg-white/[0.1] text-white" : "bg-jb text-black"}`}>
          <Clock3 size={20} aria-hidden /> {busy ? "Working" : inNow ? "Clock out" : "Clock in"}
        </button>
      )}
    </section>
  );
}

/** Today's itineraries with checkboxes, then the last place you were seen. */
function Today({ open, canDone, phone }) {
  const { user } = useAuth();
  const { state: clock } = useClock();
  const home = useApi(open ? "/activity/home" : null);
  const [lastGeo, setLastGeo] = useState(null);
  const clk = home.data?.clock;

  // today's clock-in place, else the newest of my own posts that carries one
  useEffect(() => {
    if (!open || !user?.id) return undefined;
    if (clk?.geo) { setLastGeo({ geo: clk.geo, at: clk.time_in }); return undefined; }
    let live = true;
    api.get("/activity/feed", { params: { actor: user.id, limit: 12 } })
      .then((r) => { const p = r.data.items.find((x) => x.geo?.lat != null); if (live) setLastGeo(p ? { geo: p.geo, at: p.at } : null); })
      .catch(() => {});
    return () => { live = false; };
  }, [open, user?.id, clk?.geo, clk?.time_in, clock?.time_in]);

  return (
    <section aria-label="Today" data-testid="me-today">
      {home.data && !home.data.itinerary.length
        ? <p className="rounded-2xl bg-white/[0.045] p-3.5 text-[14px] text-white/65">Nothing planned today.</p>
        : home.data
        ? <ItineraryRows items={home.data.itinerary} doneCount={home.data.itinerary_done} onDone={home.reload} canDone={canDone} limit={phone ? 3 : 2} />
        : <div aria-hidden className="h-[88px] animate-pulse rounded-2xl bg-white/[0.045] motion-reduce:animate-none" />}
      <div className="mt-3 flex items-start gap-2.5 px-1">
        <MapPin size={15} className="mt-[3px] shrink-0 text-white/40" aria-hidden />
        <div className="min-w-0 text-[13px] leading-snug">
          <p className="font-semibold text-white/80">Last known location</p>
          {lastGeo
            ? <PlaceButton variant="link" geo={lastGeo.geo} who={user?.name} when={fmtTime(lastGeo.at)} className="mt-0.5 block" title="Last known location" />
            : <p className="mt-0.5 text-white/50">None yet. It is saved when you clock in or post.</p>}
        </div>
      </div>
    </section>
  );
}

function Body({ open, onDone, onReportBug, phone, onSignOut }) {
  const { can } = useAuth();
  const { pref, setPref } = useTheme();
  const { start } = useTour();
  const unread = useUnread();
  const install = useInstall();
  const hasEmployee = !!useClock().state?.has_employee;
  const done = (fn) => () => { onDone(); fn?.(); };

  return (
    <div className="flex flex-col gap-3.5 lg:gap-3">
      <Header onDone={onDone} />
      <ClockCard onDone={onDone} />
      <Today open={open} canDone={can("comms", "edit")} phone={phone} />

      <Group label="Shortcuts">
        <Row icon={Briefcase} to="/account/work" onClick={onDone}>My work</Row>
        {hasEmployee && <Row icon={ReceiptText} to="/account/work/payslips" onClick={onDone}>Payslips</Row>}
        <Row icon={Bell} to="/notifications" onClick={onDone} trailing={<Count n={unread} />}>Notifications</Row>
        {can("ai") && <Row icon={Sparkles} onClick={done(openAce)}>{brandName("ai")}</Row>}
        <Row icon={LifeBuoy} to="/help" onClick={onDone}>{brandName("help")}</Row>
        <Row icon={Compass} onClick={done(start)}>Take the tour</Row>
        <Row icon={Rocket} onClick={done(openOnboarding)} data-testid="me-replay-onboarding">Replay getting started</Row>
        {onReportBug && <Row icon={Bug} onClick={done(onReportBug)}>Report a bug</Row>}
        {install.available && !install.installed && (
          <Row icon={Download} onClick={done(() => (install.canPrompt ? promptInstall() : reopenInstall()))}>Install the app</Row>
        )}
      </Group>

      <div className="sticky bottom-0 z-10 -mx-3.5 mt-auto flex flex-col gap-2 bg-[rgb(var(--glass-tint))] px-3.5 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-2 lg:gap-1.5">
        <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 rounded-2xl bg-white/[0.045] p-1">
          {THEMES.map(({ value, label, icon: I }) => (
            <button key={value} type="button" role="radio" aria-checked={pref === value} onClick={() => setPref(value)}
                    className={`flex min-h-11 lg:min-h-9 items-center justify-center gap-1.5 rounded-xl text-[13px] font-semibold transition-colors active:scale-[0.97] ${
                      pref === value ? "bg-white/[0.14] text-white" : "text-white/55 hover:text-white"}`}>
              <I size={15} aria-hidden /> {label}
            </button>
          ))}
        </div>

        <Group label="Sign out">
          <Row icon={LogOut} danger data-testid="me-sign-out" onClick={done(onSignOut)}>Sign out</Row>
        </Group>
      </div>
    </div>
  );
}

/** Mounted once in the shell. Listens for `openMe()`. */
export function MeHost({ onReportBug }) {
  const phone = usePhone();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const on = () => setOpen(true);
    window.addEventListener("jb:open-me", on);
    return () => window.removeEventListener("jb:open-me", on);
  }, []);
  const close = () => setOpen(false);
  const { logout } = useAuth();
  const nav = useNavigate();
  const [confirmUi, ask] = useConfirm();
  const signOut = async () => {
    const go = async () => { await logout(); nav("/", { replace: true }); };
    const n = await unsentCount();
    if (!n) return go();
    ask({ title: "Sign out with unsent changes?", text: `${n} change${n === 1 ? "" : "s"} made offline ${n === 1 ? "hasn't" : "haven't"} been sent yet. Signing out deletes ${n === 1 ? "it" : "them"} from this device.`,
      action: "Sign out anyway", keep: "Stay signed in" }, go);
  };
  return (
    <>
    {confirmUi}
    <Sheet open={open} onOpenChange={setOpen}>
      {phone ? (
        <SheetContent side="bottom" handle aria-describedby={undefined} data-testid="me-sheet"
                      className="max-h-[calc(100dvh-5rem-env(safe-area-inset-top))] overflow-y-auto rounded-t-[28px] border-white/[0.06] glass px-3.5 pb-0 pt-1.5 text-white">
          <SheetTitle className="sr-only">Me</SheetTitle>
          <SheetDescription className="sr-only">Your clock, today, shortcuts, appearance and sign out</SheetDescription>
          <Body open={open} onDone={close} onReportBug={onReportBug} phone={phone} onSignOut={signOut} />
        </SheetContent>
      ) : (
        <SheetContent side="right" aria-describedby={undefined} data-testid="me-sheet" overlayClassName="bg-black/30"
                      className="inset-y-3 right-3 h-auto w-[400px] max-w-[calc(100vw-1.5rem)] overflow-y-auto rounded-3xl border border-white/[0.08] glass p-3.5 text-white shadow-2xl sm:max-w-[400px] [&>button.absolute]:hidden">
          <SheetTitle className="sr-only">Me</SheetTitle>
          <SheetDescription className="sr-only">Your clock, today, shortcuts, appearance and sign out</SheetDescription>
          <Body open={open} onDone={close} onReportBug={onReportBug} phone={phone} onSignOut={signOut} />
        </SheetContent>
      )}
    </Sheet>
    </>
  );
}

/** The phone top bar's avatar button (a dot when something is unread). */
export function PhoneMeButton() {
  const { user } = useAuth();
  const unread = useUnread();
  return (
    <button type="button" data-tour="account" onClick={openMe} aria-haspopup="dialog"
            aria-label={`Me${unread ? `, ${unread} unread notifications` : ""}`}
            className="relative grid h-11 w-11 shrink-0 place-items-center rounded-full transition-transform active:scale-90">
      <Avatar user={user} size={34} />
      {unread > 0 && <span aria-hidden className="absolute right-0 top-0 h-3 w-3 rounded-full border-2 border-[rgb(var(--ink-900))] bg-jb" />}
    </button>
  );
}

/** The name and photo at the top right on a computer. */
export function MeButton() {
  const { user } = useAuth();
  return (
    <button type="button" data-tour="account" onClick={openMe} aria-haspopup="dialog" aria-label="Me"
            className="flex items-center gap-2.5 rounded-full py-1 pl-3 pr-1 transition-colors hover:bg-white/[0.08] active:scale-[0.98]">
      <span className="hidden text-right sm:block">
        <span className="block text-sm font-semibold leading-none">{user?.name}</span>
        <span className="mt-1 block text-[11px] text-white/55">{rolesOf(user)}</span>
      </span>
      <Avatar user={user} size={36} />
    </button>
  );
}

/** The profile row at the bottom of the sidebar and the phone menu drawer. */
export function ProfileRow({ rail, onNavigate }) {
  const { user } = useAuth();
  const row = "group flex w-full min-w-0 items-center gap-3 rounded-2xl bg-white/[0.04] p-2 text-left transition-colors hover:bg-white/[0.07] active:scale-[0.98]";
  return (
    <button type="button" data-testid="sidebar-profile" aria-haspopup="dialog" aria-label={`${user?.name || "Your"} profile`} title={rail ? user?.name : undefined}
            onClick={() => { onNavigate?.(); openMe(); }} className={rail ? "rounded-full transition active:scale-90" : row}>
      <Avatar user={user} size={rail ? 36 : 38} />
      {!rail && (
        <>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold leading-tight">{user?.name}</span>
            <span className="mt-0.5 block truncate text-[11px] text-white/55">{rolesOf(user)}</span>
          </span>
          <ChevronsUpDown size={15} className="shrink-0 text-white/30" aria-hidden />
        </>
      )}
    </button>
  );
}
