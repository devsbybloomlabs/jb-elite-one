/**
 * The five onboarding chapters (P21 G). Each opens with its own heading, focused for screen readers and keyboards.
 * Settings change at once and are saved exactly as Account settings saves them (same prefs, same routes).
 */
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Bell, Briefcase, Building2, Camera, Check, Compass, GitBranch, Grip, Home, KeyRound, List, MapPin, Monitor, Moon, ShieldCheck, Sun, UserRound, Users, Waves } from "lucide-react";
import Avatar from "@/components/layout/Avatar";
import { NeedsYou, TodayFigure } from "@/components/today";
import { Button } from "@/components/ui";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import LatticeLoader from "@/components/ui/motion/LatticeLoader";
import { Switch } from "@/components/ui/shadcn/switch";
import { LocationHelpBody } from "@/components/attendance/LocationHelp";
import MfaSetup from "@/pages/MfaSetup";
import { api, errorText } from "@/lib/api";
import { firstName } from "@/lib/arrival";
import { useAuth } from "@/lib/auth";
import { refreshAvatars } from "@/lib/avatars";
import { brandName } from "@/lib/brand";
import { useEffects } from "@/lib/effects";
import { roleLabel } from "@/lib/format";
import { locateChecked } from "@/lib/geo";
import { cue, feedbackOn, setFeedbackOn } from "@/lib/haptics";
import { landingPath } from "@/lib/landing";
import { squarePhoto } from "@/lib/photo";
import { useTheme } from "@/lib/theme";
import { buildSteps } from "@/lib/tour";
import { useApi } from "@/lib/useApi";
import { enablePush, pushSupported } from "@/lib/webpush";

function Heading({ children, lead }) {
  const ref = useRef(null);
  useEffect(() => { ref.current?.focus({ preventScroll: true }); }, []);
  return (
    <div className="mb-5">
      <h2 ref={ref} tabIndex={-1} className="text-[24px] font-bold leading-tight tracking-tight outline-none sm:text-[28px]">{children}</h2>
      {lead && <p className="mt-1.5 text-[15px] leading-relaxed text-white/65">{lead}</p>}
    </div>
  );
}

const Card = ({ children, className = "" }) => <div className={`rounded-2xl bg-white/[0.05] p-4 light:bg-ink-800 light:ring-1 light:ring-white/10 ${className}`}>{children}</div>;

function Fact({ icon: Icon, label, value, testid }) {
  return (
    <div className="flex items-center gap-3 py-2" data-testid={testid}>
      <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft"><Icon size={18} /></span>
      <div className="min-w-0">
        <p className="text-[12px] font-semibold uppercase tracking-wider text-white/50">{label}</p>
        <p className="truncate text-[15px] font-semibold">{value}</p>
      </div>
    </div>
  );
}

/* 1 ---------- welcome: name, role, team and manager ---------- */

export function ChapterWelcome() {
  const { user } = useAuth();
  const me = useApi("/hr/me");
  const roles = (user?.role_ids || []).map(roleLabel).join(", ");
  const team = me.data?.department || user?.department || null;
  const manager = me.data?.manager;
  return (
    <div>
      <div className="flex items-start gap-4">
        <Avatar user={user} size={64} className="mt-1" />
        <div className="min-w-0 flex-1">
          <Heading lead="Two minutes to set things up the way you like. Skip any part you want.">
            Welcome to JB Elite One{firstName(user?.name) ? `, ${firstName(user.name)}` : ""}
          </Heading>
        </div>
      </div>
      <Card className="grid gap-1 sm:grid-cols-3">
        <Fact icon={Briefcase} label="Role" value={roles || "Staff"} testid="onboarding-role" />
        <Fact icon={Users} label="Team" value={me.loading && !me.data ? "Loading" : team || "Not set yet"} testid="onboarding-team" />
        <Fact icon={UserRound} label="Manager" value={me.loading && !me.data ? "Loading" : manager ? manager.name : "None on file"} testid="onboarding-manager" />
      </Card>
      {me.data && !me.data.has_employee && (
        <p className="mt-3 text-[13px] leading-relaxed text-white/55">HR has not linked an employee record to your account yet, so team, manager and clock-in appear once they do.</p>
      )}
    </div>
  );
}

/* 2 ---------- your day starts here: their own first screen ---------- */

const LANDINGS = {
  "/today": { name: "Today", icon: Home, text: "Your own numbers for today, what needs you, and shortcuts to the work you do most." },
  "/home": { name: brandName("home"), icon: Home, text: "The team feed, your clock, today's visits and tasks, and the morning brief." },
  "/hr": { name: `${brandName("hr")} overview`, icon: Users, text: "Who is in, leave and overtime waiting for you, contracts ending and payroll." },
  "/dashboard": { name: brandName("dashboard"), icon: Building2, text: "The company's headline numbers and the morning digest." },
};

function TodayPreview() {
  const d = useApi("/today");
  if (d.error) return <p className="text-[14px] text-white/60">The preview could not load. You will see it when you close this.</p>;
  if (!d.data) return <LatticeLoader label="Loading your first screen" showTimer={false} />;
  return (
    <div inert aria-label="Preview of your first screen" className="pointer-events-none space-y-4" data-testid="onboarding-preview">
      <p className="text-[17px] font-bold">{d.data.title && d.data.title !== "Today" ? d.data.title : "Today"}</p>
      {d.data.figures?.length > 0 && (
        <ul className="grid grid-cols-2 gap-2.5">
          {d.data.figures.slice(0, 4).map((n) => <li key={n.key} className="flex min-w-0 flex-col [&>*]:flex-1"><TodayFigure n={n} /></li>)}
        </ul>
      )}
      <NeedsYou items={(d.data.needs || []).slice(0, 2)} more={Math.max(0, (d.data.needs_total || 0) - 2)} moreLink={null} />
    </div>
  );
}

export function ChapterDay() {
  const { user, can } = useAuth();
  const path = landingPath(user?.role_ids, can, user?.first_view);
  const l = LANDINGS[path] || LANDINGS["/home"];
  const Icon = l.icon;
  return (
    <div>
      <Heading lead={`Every time you sign in you land on ${l.name}. ${l.text}`}>Your day starts here</Heading>
      <Card className="overflow-hidden" >
        <div className="mb-3 flex items-center gap-2 text-[13px] font-semibold text-jb-soft"><Icon size={16} aria-hidden /> {l.name}</div>
        {path === "/today" ? <TodayPreview /> : (
          <ul className="grid gap-2 text-[14px] text-white/75" data-testid="onboarding-preview">
            {l.text.replace(/\.$/, "").split(/, | and /).map((s) => (
              <li key={s} className="flex items-start gap-2"><Check size={16} aria-hidden className="mt-0.5 shrink-0 text-jb-soft" /> <span>{s.charAt(0).toUpperCase() + s.slice(1)}</span></li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

/* 3 ---------- make it yours ---------- */

const ChapterRow = ({ title, note, children }) => (
  <div className="py-3 first:pt-0 last:pb-0">
    <p className="text-[15px] font-semibold">{title}</p>
    {note && <p className="mb-2 mt-0.5 text-[13px] leading-relaxed text-white/55">{note}</p>}
    <div className={note ? "" : "mt-2"}>{children}</div>
  </div>
);

export function ChapterYours() {
  const { user, reload, appearance } = useAuth();
  const { pref, setPref } = useTheme();
  const fx = useEffects();
  const [sound, setSound] = useState(feedbackOn);
  const [busy, setBusy] = useState(false);
  const file = useRef(null);

  const pickPhoto = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    setBusy(true);
    try {
      await api.patch("/auth/me/profile", { photo: await squarePhoto(f) });
      await reload();
      refreshAvatars();
      toast.success("Photo updated");
    } catch (err) { toast.error(errorText(err)); } finally { setBusy(false); }
  };
  const pickBackground = async (v) => { try { await fx.setBackground(v); } catch (e) { toast.error(errorText(e)); } };

  return (
    <div>
      <Heading lead="Change any of these later in Account settings.">Make it yours</Heading>
      <Card className="divide-y divide-white/[0.06]">
        <ChapterRow title="Photo" note="People see it beside your posts, approvals and on the team list. Never a clock-in picture.">
          <div className="flex items-center gap-3">
            <Avatar user={user} size={52} />
            <Button type="button" variant="ghost" busy={busy} onClick={() => file.current?.click()} className="min-h-11">
              <Camera size={16} aria-hidden /> {user?.photo ? "Change photo" : "Add a photo"}
            </Button>
            <input ref={file} type="file" accept="image/*" className="hidden" onChange={pickPhoto} aria-label="Choose a photo" />
          </div>
        </ChapterRow>
        <ChapterRow title="Theme">
          <RubberSegment aria-label="Theme" value={pref} onChange={(v) => setPref(v)} className="w-full"
                         items={[{ value: "light", label: "Light", icon: Sun }, { value: "dark", label: "Dark", icon: Moon }, { value: "system", label: "Auto", icon: Monitor }]} />
        </ChapterRow>
        <ChapterRow title="Motion and effects" note="Full: glass and every animation. Light: short fades. Off: solid and still. Auto picks for this device.">
          <RubberSegment aria-label="Motion and effects" value={fx.pref} onChange={(v) => fx.setPref(v)} className="w-full"
                         items={[{ value: "auto", label: "Auto" }, { value: "full", label: "Full" }, { value: "light", label: "Light" }, { value: "off", label: "Off" }]} />
        </ChapterRow>
        <ChapterRow title="Menu" note="Compact shows one group of the side menu at a time.">
          <RubberSegment aria-label="Menu" value={fx.nav} onChange={(v) => fx.setNav(v)} className="w-full"
                         items={[{ value: "normal", label: "Normal", icon: List }, { value: "compact", label: "Compact", icon: GitBranch }]} />
        </ChapterRow>
        {appearance?.backgrounds && (
          <ChapterRow title="Background" note="A moving background behind every page, on large screens at Full.">
            <RubberSegment aria-label="Background" value={fx.background} onChange={pickBackground} className="w-full"
                           items={[{ value: "none", label: "None" }, { value: "dots", label: "Dot grid", icon: Grip }, { value: "fibers", label: "Ghost fibers", icon: Waves }]} />
          </ChapterRow>
        )}
        <ChapterRow title="Sounds and haptics">
          <label className="flex min-h-11 cursor-pointer items-center justify-between gap-4">
            <span className="text-[14px] text-white/70">A light tap and a soft blip when you clock in, approve or post</span>
            <Switch checked={sound} aria-label="Sounds and haptics" onCheckedChange={(v) => { setSound(v); setFeedbackOn(v); if (v) cue("approve"); }} />
          </label>
        </ChapterRow>
      </Card>
    </div>
  );
}

/* 4 ---------- permissions, each explained before the browser asks ---------- */

function Permission({ icon: Icon, title, why, state, tone, children, testid }) {
  return (
    <Card className="flex gap-3.5" >
      <span aria-hidden className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft"><Icon size={19} /></span>
      <div className="min-w-0 flex-1" data-testid={testid}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <p className="text-[15px] font-semibold">{title}</p>
          {state && <p className={`text-[13px] font-semibold ${tone === "good" ? "text-emerald-300" : tone === "warn" ? "text-amber-300" : "text-white/55"}`}>{state}</p>}
        </div>
        <p className="mt-0.5 text-[14px] leading-relaxed text-white/65">{why}</p>
        {children && <div className="mt-3">{children}</div>}
      </div>
    </Card>
  );
}

const onIos = () => /iPhone|iPad|iPod/.test(navigator.userAgent || "");
const installed = () => { try { return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true; } catch { return false; } };

function NotifyPermission() {
  const supported = pushSupported();
  const [perm, setPerm] = useState(() => (supported ? Notification.permission : "unsupported"));
  const ask = async () => { try { setPerm(await enablePush()); } catch { setPerm(Notification.permission); } };
  const iosOutside = onIos() && !installed();
  const state = perm === "granted" ? "Allowed" : perm === "denied" ? "Blocked" : null;
  return (
    <Permission icon={Bell} title="Notifications" testid="permission-notifications" state={state} tone={perm === "granted" ? "good" : perm === "denied" ? "warn" : undefined}
                why="Approvals, mentions and reminders reach you even when JB Elite One is closed. Everything also stays in your Notifications list.">
      {iosOutside ? <p className="text-[13px] text-white/55">On iPhone, add JB Elite One to your Home Screen first (Share, then Add to Home Screen), then allow notifications there.</p>
        : perm === "default" ? <Button type="button" variant="ghost" onClick={ask} className="min-h-11">Allow notifications</Button>
        : perm === "denied" ? <p className="text-[13px] text-white/55">Your browser is blocking them. Allow notifications for this site in the browser's settings.</p>
        : perm === "unsupported" ? <p className="text-[13px] text-white/55">This browser cannot show notifications. You will still see everything in the app.</p>
        : null}
    </Permission>
  );
}

function LocationPermission() {
  const [st, setSt] = useState(null);  // null | "asking" | "granted" | reason
  const ask = async () => {
    setSt("asking");
    try { await locateChecked({ highAccuracy: false }); setSt("granted"); } catch (e) { setSt(e?.reason || "timeout"); }
  };
  return (
    <Permission icon={MapPin} title="Location for clock-in" testid="permission-location" state={st === "granted" ? "Allowed" : null} tone="good"
                why="Only when you clock in, to confirm the office or customer you are at. Never in the background unless you turn on sharing while clocked in.">
      {st === null && <Button type="button" variant="ghost" onClick={ask} className="min-h-11">Allow location</Button>}
      {st === "asking" && <LatticeLoader label="Waiting for your browser" showTimer={false} />}
      {st && st !== "asking" && st !== "granted" && <LocationHelpBody reason={st} />}
    </Permission>
  );
}

function PrivacyPermission() {
  const [notice, setNotice] = useState(null);
  const [failed, setFailed] = useState(false);
  const load = () => { setFailed(false); api.get("/hr/me/privacy").then((r) => setNotice(r.data)).catch(() => setFailed(true)); };
  useEffect(load, []);
  if (failed) {
    return <p className="text-sm text-white/65" role="alert">The privacy notice didn't load. <button type="button" onClick={load} className="font-semibold text-jb-soft hover:underline">Try again</button>. You'll also see it the first time you clock in.</p>;
  }
  if (!notice) return null;
  const accept = async () => {
    try { await api.post("/hr/me/privacy/accept", { version: notice.version }); setNotice({ ...notice, accepted: true }); } catch (e) { toast.error(errorText(e)); }
  };
  return (
    <Permission icon={ShieldCheck} title="Clock-in privacy notice" testid="permission-privacy" state={notice.accepted ? "Accepted" : "Waiting for your OK"} tone={notice.accepted ? "good" : "warn"}
                why={notice.text}>
      {!notice.accepted && <Button type="button" variant="ghost" onClick={accept} className="min-h-11">I have read it and accept</Button>}
    </Permission>
  );
}

function MfaPermission() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <Permission icon={KeyRound} title="Two-factor sign-in" testid="permission-mfa" state={user?.mfa_enabled ? "On" : "Off"} tone={user?.mfa_enabled ? "good" : "warn"}
                why="A 6-digit code from an authenticator app on your phone, on top of your password, so a stolen password alone cannot open your account. You can also set it up later in Account settings.">
      {!user?.mfa_enabled && !open && <Button type="button" variant="ghost" onClick={() => setOpen(true)} className="min-h-11">Set up two-factor sign-in</Button>}
      {/* mounted only when asked: setup mints a new authenticator secret */}
      {!user?.mfa_enabled && open && <div className="rounded-2xl bg-inset p-4"><MfaSetup embedded /></div>}
    </Permission>
  );
}

export function ChapterPermissions() {
  return (
    <div>
      <Heading lead="Each one is explained first. Your browser only asks when you tap.">Permissions</Heading>
      <div className="grid gap-3">
        <NotifyPermission />
        <LocationPermission />
        <PrivacyPermission />
        <MfaPermission />
      </div>
    </div>
  );
}

/* 5 ---------- hand off to the tour ---------- */

export function ChapterTour({ onFinish }) {
  const { user, can } = useAuth();
  const stops = buildSteps(user, can, { trimmed: true });
  return (
    <div>
      <Heading lead={`A short spotlight tour of the ${stops.length} things you will use most in your role. It takes about a minute.`}>Look around</Heading>
      <Card>
        <ol className="grid gap-2 text-[14px] text-white/75" data-testid="onboarding-tour-stops">
          {stops.map((s, i) => (
            <li key={s.id} className="flex items-center gap-3">
              <span aria-hidden className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-white/10 text-[12px] font-bold">{i + 1}</span>
              <span>{s.title}</span>
            </li>
          ))}
        </ol>
      </Card>
      <div className="mt-4 flex flex-wrap items-center gap-2 text-[13px] text-white/55">
        <Compass size={15} aria-hidden /> Retake it any time from your Me sheet or Help Desk.
      </div>
      <div className="mt-3">
        <button type="button" onClick={onFinish} data-testid="onboarding-finish"
                className="min-h-11 rounded-full px-4 text-[14px] font-semibold text-jb-soft transition hover:bg-white/[0.06]">
          Finish without the tour
        </button>
      </div>
    </div>
  );
}
