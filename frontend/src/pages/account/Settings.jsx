/**
 * Account settings (the Settings half of Account; P15, BugSmash #11). Grouped like iOS Settings: one calm column of rounded groups, each row
 * shows its state and opens its own small editor in place. Profile, sign-in and security (password, two-factor,
 * signed-in devices), notifications, appearance, privacy and location, and signing out everywhere.
 */
import { refreshAvatars } from "@/lib/avatars";
import { squarePhoto } from "@/lib/photo";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Bell, Camera, ChevronDown, Fingerprint, GitBranch, Grip, KeyRound, Laptop, List, LogOut, Plug, MapPin, Monitor, Moon, Palette, ShieldCheck, Smartphone, Sparkles, Sun, UserRound, Volume2, Waves } from "lucide-react";
import { api, errorText, setToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { roleLabel, timeAgo } from "@/lib/format";
import { useTheme } from "@/lib/theme";
import { cue, feedbackOn, setFeedbackOn } from "@/lib/haptics";
import MfaSetup from "@/pages/MfaSetup";
import Avatar from "@/components/layout/Avatar";
import { Alert, Button, Input } from "@/components/ui";
import { Switch } from "@/components/ui/shadcn/switch";
import CodeSlots from "@/components/ui/motion/CodeSlots";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import { useEffects } from "@/lib/effects";
import { startRegistration } from "@simplewebauthn/browser";
import { confirmItsYou, passkeysSupported, stepUpHeaders } from "@/lib/stepup";
import { useConfirm } from "@/components/biz";
import ConnectedApps from "./ConnectedApps";
import LinkedMicrosoft from "@/pages/account/MicrosoftSettings"; // P26D

/* ---------- building blocks ---------- */

function Section({ title, note, children }) {
  return (
    <section aria-label={title} className="mb-7">
      <h2 className="mb-2 px-4 text-[13px] font-semibold text-white/50">{title}</h2>
      <div className="flex flex-col gap-px rounded-3xl bg-white/[0.045] p-1.5">{children}</div>
      {note && <p className="mt-2 px-4 text-xs leading-relaxed text-white/40">{note}</p>}
    </section>
  );
}

/** A settings row. With children it is a disclosure: the editor opens below it. */
function Row({ icon: Icon, title, value, tone, children, defaultOpen = false, onToggle, id }) {
  const [open, setOpen] = useState(defaultOpen);
  const expandable = children !== undefined;
  const head = (
    <>
      <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft"><Icon size={18} strokeWidth={2.1} /></span>
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-semibold">{title}</span>
        {value && <span className={`mt-0.5 block text-[13px] ${tone === "good" ? "text-emerald-300" : tone === "warn" ? "text-amber-300" : "text-white/50"}`}>{value}</span>}
      </span>
      {expandable && <ChevronDown size={17} aria-hidden className={`shrink-0 text-white/30 transition-transform duration-300 ${open ? "rotate-180" : ""}`} />}
    </>
  );
  return (
    <div id={id} className="rounded-2xl">
      {expandable ? (
        <button type="button" aria-expanded={open} onClick={() => { setOpen(!open); onToggle?.(!open); }}
                className="flex w-full items-center gap-3.5 rounded-2xl px-3 py-3 text-left transition-colors hover:bg-white/[0.05] active:scale-[0.99]">{head}</button>
      ) : <div className="flex items-center gap-3.5 px-3 py-3">{head}</div>}
      {expandable && (
        <div className={`grid transition-[grid-template-rows] duration-300 ease-out motion-reduce:transition-none ${open ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
          <div className="overflow-hidden">
            <div inert={open ? undefined : true} className="px-3 pb-4 pt-1">{children}</div>
          </div>
        </div>
      )}
    </div>
  );
}

const Toggle = ({ label, checked, onChange, disabled }) => (
  <label className="flex min-h-[44px] cursor-pointer items-center justify-between gap-4 rounded-xl px-3 py-2 transition-colors hover:bg-white/[0.04]">
    <span className="text-[15px]">{label}</span>
    <Switch checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={label} />
  </label>
);

/* ---------- profile ---------- */

function Profile() {
  const { user, reload } = useAuth();
  const [form, setForm] = useState({ name: user?.name || "", phone: user?.phone || "" });
  const [busy, setBusy] = useState(false);
  const file = useRef(null);
  const dirty = form.name.trim() !== (user?.name || "") || form.phone.trim() !== (user?.phone || "");

  const save = async (patch, ok) => {
    setBusy(true);
    try {
      await api.patch("/auth/me/profile", patch);
      await reload();
      if ("photo" in patch) refreshAvatars();
      toast.success(ok);
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  const pick = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    try { await save({ photo: await squarePhoto(f) }, "Photo updated"); } catch (err) { toast.error(err.message); }
  };

  return (
    <section aria-label="Profile" className="mb-7 rounded-3xl bg-white/[0.045] p-5">
      <div className="flex items-center gap-4">
        <button type="button" onClick={() => file.current?.click()} aria-label="Change photo"
                className="group relative shrink-0 rounded-full transition-transform active:scale-95">
          <Avatar user={user} size={84} />
          <span className="absolute -bottom-0.5 -right-0.5 grid h-8 w-8 place-items-center rounded-full bg-jb text-black ring-4 ring-ink-800"><Camera size={15} /></span>
        </button>
        <input ref={file} type="file" accept="image/*" className="hidden" onChange={pick} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-xl font-bold leading-tight">{user?.name}</p>
          <p className="mt-0.5 truncate text-sm text-white/50">{user?.email}</p>
          <p className="mt-0.5 text-sm text-white/50">{user?.role_ids?.map(roleLabel).join(", ")}</p>
          {user?.photo && (
            <button type="button" onClick={() => save({ photo: "" }, "Photo removed")} className="mt-1.5 text-xs font-semibold text-jb-soft hover:underline">Remove photo</button>
          )}
        </div>
      </div>
      <form onSubmit={(e) => { e.preventDefault(); save({ name: form.name, phone: form.phone }, "Profile saved"); }} className="mt-5 grid gap-3 sm:grid-cols-2">
        <Input label="Name" required maxLength={80} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <Input label="Mobile number" type="tel" inputMode="tel" autoComplete="tel" placeholder="+63 9XX XXX XXXX" maxLength={40} value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        <div className="sm:col-span-2"><Button type="submit" busy={busy} disabled={!dirty}>Save</Button></div>
      </form>
    </section>
  );
}

/* ---------- security ---------- */

function PasswordEditor() {
  const { reload } = useAuth();
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState({});
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { data } = await api.post("/auth/password", pw);
      setToken(data.access_token);
      setPw({ current_password: "", new_password: "" });
      setMsg({ ok: "Password changed. Your other devices were signed out." });
      reload();  // drops the temporary-password banner
    } catch (err) { setMsg({ err: errorText(err) }); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <Input label="Current password" type="password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
      <Input label="New password" type="password" autoComplete="new-password" minLength={10} required hint="At least 10 characters" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
      <Alert>{msg.err}</Alert>
      <Alert kind="info">{msg.ok}</Alert>
      <Button type="submit" busy={busy}>Change password</Button>
    </form>
  );
}

function MfaEditor() {
  const { user, reload } = useAuth();
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (!user?.mfa_enabled) return <MfaSetup embedded />;
  const off = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      await api.post("/auth/mfa/disable", { code });
      setCode("");
      await reload();
      toast.success("Two-factor sign-in is off. Set it up again to reset your authenticator.");
    } catch (e2) { setErr(errorText(e2)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={off} className="space-y-3">
      <p className="text-sm text-white/60">To reset your authenticator, turn two-factor sign-in off with a code from the app you use now, then set it up again with the new phone.</p>
      <CodeSlots label="6-digit code" required value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
      <Alert>{err}</Alert>
      <Button type="submit" variant="danger" busy={busy}>Turn off to reset</Button>
    </form>
  );
}

function Devices() {
  const [items, setItems] = useState(null);
  const load = useCallback(() => api.get("/auth/sessions").then((r) => setItems(r.data.items)).catch(() => setItems([])), []);
  useEffect(() => { load(); }, [load]);
  const [confirmUi, ask] = useConfirm();
  const end = (id) => ask({ title: "Sign out of that device?", text: "Whoever uses it will have to sign in again.", action: "Sign out" }, async () => {
    try { await api.delete(`/auth/sessions/${id}`); toast.success("Signed out of that device"); load(); } catch (e) { toast.error(errorText(e)); }
  });
  const endOthers = async () => {
    try {
      const { data } = await api.post("/auth/sessions/end-others");
      setToken(data.access_token);
      toast.success("Signed out of every other device");
      load();
    } catch (e) { toast.error(errorText(e)); }
  };
  const others = (items || []).filter((s) => !s.current).length;
  return (
    <div className="space-y-1">
      {confirmUi}
      {items === null && <p className="px-1 py-3 text-sm text-white/40">Loading</p>}
      {(items || []).map((s) => {
        const Icon = /iPhone|iPad|Android/.test(s.device) ? Smartphone : Laptop;
        return (
          <div key={s.id} className="flex items-center gap-3 rounded-xl px-1 py-2">
            <Icon size={18} aria-hidden className="shrink-0 text-white/40" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14px] font-semibold">{s.device}{s.current && <span className="ml-2 rounded-full bg-jb/15 px-2 py-0.5 text-[11px] font-bold text-jb-soft">This device</span>}</p>
              <p className="text-xs text-white/45">{s.current ? "Active now" : `Last active ${timeAgo(s.last_seen)}`}{(s.where || s.ip) ? ` · ${s.where || s.ip}` : ""}</p>
            </div>
            {!s.current && <button type="button" onClick={() => end(s.id)} className="rounded-full px-3 py-1.5 text-xs font-semibold text-red-300 transition hover:bg-red-500/10 active:scale-95">Sign out</button>}
          </div>
        );
      })}
      {items && items.length === 0 && <p className="px-1 py-3 text-sm text-white/40">Nothing to show yet.</p>}
      {others > 0 && <div className="pt-2"><Button variant="ghost" onClick={endOthers}>Sign out of the other {others === 1 ? "device" : `${others} devices`}</Button></div>}
    </div>
  );
}

/* ---------- passkeys (P22) ---------- */

/** Passkeys: Face ID, fingerprint, Windows Hello or a security key, used to confirm it's you when clocking in or out.
 *  Adding one asks for the password first (so a borrowed unlocked device cannot add its own), then a second tap makes
 *  the passkey (browsers only make one straight after a tap). */
function Passkeys() {
  const [items, setItems] = useState(null);
  const [prepared, setPrepared] = useState(null);  // registration options, ready for the "Create passkey" tap
  const [busy, setBusy] = useState(false);
  const [confirmUi, ask] = useConfirm();
  const supported = passkeysSupported();
  const load = useCallback(() => api.get("/auth/passkeys").then((r) => setItems(r.data.items)).catch(() => setItems([])), []);
  useEffect(() => { load(); }, [load]);

  const start = async () => {
    const token = await confirmItsYou({ purpose: "passkey", passkeys: items?.length || 0, offlineLabel: false,
      title: "Confirm it's you", reason: "Before adding a passkey, confirm it's you." });
    if (!token) return;
    setBusy(true);
    try {
      const r = await api.post("/auth/passkeys/options", {}, { headers: stepUpHeaders(token) });
      setPrepared(r.data);
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  const create = async () => {
    if (!prepared) return;
    setBusy(true);
    try {
      const credential = await startRegistration({ optionsJSON: prepared.options });
      await api.post("/auth/passkeys", { challenge_id: prepared.challenge_id, credential });
      toast.success("Passkey added. Use it to confirm it's you when you clock in or out.");
      load();
    } catch (e) {
      const n = e?.name;
      toast.error(n === "NotAllowedError" || n === "AbortError" ? "The passkey was not made. Try again when you're ready."
        : n === "InvalidStateError" ? "This device already has a passkey for your account." : errorText(e));
    } finally { setPrepared(null); setBusy(false); }
  };
  const remove = (p) => ask({ title: `Remove ${p.name}?`, text: "You won't be able to use it to confirm it's you. You can add it again later.",
    action: "Remove passkey", keep: "Keep it", hold: true }, async () => {
    try { await api.delete(`/auth/passkeys/${p.id}`); toast.success("Passkey removed"); load(); } catch (e) { toast.error(errorText(e)); }
  });

  return (
    <div className="space-y-1" data-testid="passkeys">
      {items === null && <p className="px-1 py-3 text-sm text-white/40">Loading</p>}
      {(items || []).map((p) => (
        <div key={p.id} className="flex items-center gap-3 rounded-xl px-1 py-2" data-testid="passkey-row">
          <Fingerprint size={18} aria-hidden className="shrink-0 text-white/40" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[14px] font-semibold">{p.name}</p>
            <p className="text-xs text-white/45">Added {timeAgo(p.created_at)}{p.last_used_at ? ` · last used ${timeAgo(p.last_used_at)}` : " · not used yet"}{p.rp_id ? ` · ${p.rp_id}` : ""}</p>
          </div>
          <button type="button" onClick={() => remove(p)} className="rounded-full px-3 py-1.5 text-xs font-semibold text-red-300 transition hover:bg-red-500/10 active:scale-95">Remove</button>
        </div>
      ))}
      {items && items.length === 0 && <p className="px-1 py-2 text-sm text-white/55">No passkeys yet. You confirm it's you with your password.</p>}
      <div className="pt-2">
        {!supported ? (
          <p className="px-1 text-[13px] text-white/55">This browser can't make passkeys here. Open the app in Safari, Chrome or Edge on a device with Face ID, a fingerprint or a screen lock.</p>
        ) : prepared ? (
          <Button onClick={create} busy={busy} data-testid="passkey-create"><Fingerprint size={16} aria-hidden /> Create passkey</Button>
        ) : (
          <Button variant="ghost" onClick={start} busy={busy} data-testid="passkey-add"><Fingerprint size={16} aria-hidden /> Add a passkey</Button>
        )}
      </div>
      {confirmUi}
    </div>
  );
}

/* ---------- notifications ---------- */

const TIERS = [
  { key: "urgent", title: "Urgent", note: "Things that cannot wait: approvals due, SLA breaches, stock-outs.", channels: [["email", "Email"], ["push", "Push to my phone"]] },
  { key: "admin", title: "Announcements", note: "Notices from administrators.", channels: [["email", "Email"]] },
];

function Notifications() {
  const { user, reload } = useAuth();
  const prefs = user?.prefs?.notify || {};
  const [devices, setDevices] = useState([]);
  useEffect(() => { api.get("/devices/mine").then((r) => setDevices(r.data.items)).catch(() => {}); }, []);
  const [confirmDevice, askDevice] = useConfirm();
  const removeDevice = (d) => askDevice({ title: "Remove this phone?", text: "It stops getting alerts until you allow notifications on it again.", action: "Remove" }, async () => {
    try {
      await api.delete(`/devices/${d.id}`);
      setDevices((cur) => cur.filter((x) => x.id !== d.id));
      toast.success("Phone removed. It will stop getting alerts.");
    } catch (e) { toast.error(errorText(e)); }
  });
  const set = async (tier, ch, on) => {
    try {
      await api.patch("/auth/me/prefs", { notify: { ...prefs, [tier]: { ...(prefs[tier] || {}), [ch]: on } } });
      await reload();
    } catch (e) { toast.error(errorText(e)); }
  };
  return (
    <Section title="Notifications" note="Everything always lands in your Notifications list in the app. These choices only change email and phone alerts.">
      {confirmDevice}
      {TIERS.map((t) => (
        <Row key={t.key} icon={Bell} title={t.title} value={t.note} defaultOpen>
          <div className="flex flex-col">
            {t.channels.map(([ch, label]) => <Toggle key={ch} label={label} checked={prefs[t.key]?.[ch] !== false} onChange={(on) => set(t.key, ch, on)} />)}
          </div>
        </Row>
      ))}
      <Row icon={Smartphone} title="Phones signed in for alerts"
           value={devices.length ? undefined : "None yet. Open the JB Elite One app on your phone and allow notifications."} />
      {devices.length > 0 && (
        <ul className="-mt-1 mb-1 grid gap-0.5 px-3 pb-2">
          {devices.map((d) => (
            <li key={d.id} className="flex min-h-11 items-center gap-3 rounded-xl pl-[3.25rem] text-[14px]">
              <span className="min-w-0 flex-1 truncate text-white/75">
                {d.platform === "ios" ? "iPhone" : d.platform === "android" ? "Android" : "Browser"}
                <span className="text-white/45"> · last seen {timeAgo(d.last_seen)}</span>
              </span>
              <button type="button" onClick={() => removeDevice(d)}
                      className="min-h-11 rounded-full px-3 text-[13px] font-semibold text-red-300 transition hover:bg-red-400/10 active:scale-95">Remove</button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

/* ---------- appearance, privacy ---------- */

const EFFECT_WORDS = {
  auto: "Auto: full on this device unless it asks for reduced motion or runs slowly, then light.",
  full: "Full: glass bars and sheets, every animation.",
  light: "Light: frosted bars, short fades, no moving backgrounds.",
  off: "Off: solid surfaces and no animation at all.",
};
const EFFECT_LABEL = { auto: "Auto", full: "Full", light: "Light", off: "Off" };
const BACKGROUND_WORDS = { none: "None", dots: "Dot grid", fibers: "Ghost fibers" };

function Appearance() {
  const { pref, setPref } = useTheme();
  const { appearance } = useAuth();
  const fx = useEffects();
  const [on, setOn] = useState(feedbackOn);
  const opts = [["light", "Light", Sun], ["dark", "Dark", Moon], ["system", "Auto", Monitor]];  // FIN-21: the Me sheet's word
  const pickBackground = async (v) => {
    try { await fx.setBackground(v); } catch (e) { toast.error(errorText(e)); }
  };
  return (
    <Section title="Appearance">
      <Row icon={Palette} title="Theme" value="Auto follows your device's light or dark setting. JB Elite One remembers your choice on every device you sign in on.">
        <RubberSegment aria-label="Theme" value={pref} onChange={(v) => setPref(v)} className="w-full"
                       items={opts.map(([v, label, I]) => ({ value: v, label, icon: I }))} />
      </Row>
      <Row id="motion-effects" icon={Sparkles} title="Motion and effects"
           value={fx.pref === "auto" ? `Auto (${EFFECT_LABEL[fx.level]} on this device)` : EFFECT_LABEL[fx.pref]} defaultOpen>
        <RubberSegment aria-label="Motion and effects" name="effects" value={fx.pref} onChange={(v) => fx.setPref(v)} className="w-full"
                       items={["auto", "full", "light", "off"].map((v) => ({ value: v, label: EFFECT_LABEL[v] }))} />
        <p className="mt-2 text-sm leading-relaxed text-white/65">{EFFECT_WORDS[fx.pref]} It applies at once and follows you to every device you sign in on.</p>
      </Row>
      <Row id="menu-mode" icon={fx.nav === "compact" ? GitBranch : List} title="Menu" value={fx.nav === "compact" ? "Compact" : "Normal"}>
        <RubberSegment aria-label="Menu" name="nav" value={fx.nav} onChange={(v) => fx.setNav(v)} className="w-full"
                       items={[{ value: "normal", label: "Normal", icon: List }, { value: "compact", label: "Compact", icon: GitBranch }]} />
        <p className="mt-2 text-sm leading-relaxed text-white/65">Compact shows one group of the side menu at a time, with a line to the page you are on.</p>
      </Row>
      {appearance?.backgrounds && (
        <Row id="background" icon={Waves} title="Background" value={BACKGROUND_WORDS[fx.background]}>
          <RubberSegment aria-label="Background" name="background" value={fx.background} onChange={pickBackground} className="w-full"
                         items={[{ value: "none", label: "None" }, { value: "dots", label: "Dot grid", icon: Grip }, { value: "fibers", label: "Ghost fibers", icon: Waves }]} />
          <p className="mt-2 text-sm leading-relaxed text-white/65">A moving background behind every page, on large screens only, when Motion and effects is Full.</p>
        </Row>
      )}
      <Row icon={Volume2} title="Sounds and haptics" value={on ? "On" : "Off"} tone={on ? "good" : undefined} defaultOpen>
        <p className="mb-2 text-sm leading-relaxed text-white/65">A light tap and a soft blip when you clock in, approve something or send a post. Phones that cannot vibrate only play the blip. Haptics are skipped when your device asks for reduced motion.</p>
        <Toggle label="Sounds and haptics" checked={on} onChange={(v) => { setOn(v); setFeedbackOn(v); if (v) cue("approve"); }} />
      </Row>
    </Section>
  );
}

function Privacy() {
  const [notice, setNotice] = useState(null);
  const [loc, setLoc] = useState(null);
  useEffect(() => {
    api.get("/hr/me/privacy").then((r) => setNotice(r.data)).catch(() => setNotice({ failed: true }));
    api.get("/location/consent").then((r) => setLoc(r.data)).catch(() => {});
  }, []);
  const accept = async () => {
    try { await api.post("/hr/me/privacy/accept", { version: notice.version }); setNotice({ ...notice, accepted: true }); toast.success("Thank you. Saved."); } catch (e) { toast.error(errorText(e)); }
  };
  const setConsent = async (granted) => {
    try { setLoc((await api.post("/location/consent", { granted, version: loc.version })).data); } catch (e) { toast.error(errorText(e)); }
  };
  if (!notice && !loc) return null;
  return (
    <Section title="Privacy and location" note="Your photo and location at clock-in are used only to confirm attendance. You can ask HR for a copy or a correction at any time.">
      {notice?.failed && <p className="px-1 py-3 text-sm text-white/60" role="alert">The clock-in privacy notice didn't load. Reload the page to see it.</p>}
      {notice && !notice.failed && (
        <Row icon={ShieldCheck} title="Clock-in privacy notice" value={notice.accepted ? "You accepted this notice" : "Waiting for your OK"} tone={notice.accepted ? "good" : "warn"}>
          <p className="text-sm leading-relaxed text-white/65">{notice.text}</p>
          {!notice.accepted && <div className="mt-3"><Button onClick={accept}>I have read it and accept</Button></div>}
        </Row>
      )}
      {loc?.eligible && (
        <Row icon={MapPin} title="Share my location while clocked in" value={loc.granted ? "On, only while you are clocked in" : "Off"} tone={loc.granted ? "good" : undefined}>
          <p className="mb-2 text-sm leading-relaxed text-white/65">{loc.text}</p>
          <Toggle label="Share my location while clocked in" checked={!!loc.granted} onChange={setConsent} />
        </Row>
      )}
    </Section>
  );
}

/* ---------- page ---------- */

export default function Settings() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const [confirm, setConfirm] = useState(false);
  const [mfaOpen, setMfaOpen] = useState(false);
  const everywhere = async () => {
    try { await api.post("/auth/sessions/end-all"); } catch (e) { toast.error(errorText(e)); return; }
    await logout({ server: false }); // every session already ended
    nav("/", { replace: true });
  };
  return (
    <div className="mx-auto w-full max-w-2xl pb-6">
      <Profile />

      <Section title="Sign-in and security">
        <Row icon={KeyRound} title="Password" value="Change it any time. Other devices are signed out when you do.">
          <PasswordEditor />
        </Row>
        <Row icon={ShieldCheck} title="Two-factor sign-in" value={user?.mfa_enabled ? "On" : "Off. Add a second step to protect your account."} tone={user?.mfa_enabled ? "good" : "warn"} onToggle={setMfaOpen}>
          {/* mounted only when opened: setup mints a new authenticator secret, so it must not run on page load */}
          {mfaOpen && <MfaEditor />}
        </Row>
        <Row icon={Fingerprint} title="Passkeys" value="Face ID, fingerprint or Windows Hello. Confirms it's you when you clock in or out.">
          <Passkeys />
        </Row>
        <Row icon={Laptop} title="Where you are signed in" value="Devices that can open your account right now." defaultOpen>
          <Devices />
        </Row>
      </Section>

      <LinkedMicrosoft />
      <Section title="Connected apps" note="For apps that talk to JB Elite One through MCP, such as Claude, a Bloom Connect bot or Copilot Studio.">
        <Row icon={Plug} title="Personal access tokens" value="Let another app use JB Elite One as you, with your roles.">
          <ConnectedApps />
        </Row>
      </Section>

      <Notifications />
      <Appearance />
      <Privacy />

      <Section title="Sign out">
        <Row icon={UserRound} title="Sign out everywhere" value="Ends every session, this device included. You will sign in again with your password.">
          {confirm ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="danger" onClick={everywhere}><LogOut size={15} /> Yes, sign out everywhere</Button>
              <Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button>
            </div>
          ) : <Button variant="danger" onClick={() => setConfirm(true)}>Sign out everywhere</Button>}
        </Row>
      </Section>
    </div>
  );
}
