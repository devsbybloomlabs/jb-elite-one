/**
 * The welcome after each sign-in (P21 G). A full-screen glass layer over the aurora: the logo resolves from the glow,
 * "Good morning, {first name}" (time of day in the company timezone), role and today's date, and a Lattice Loader line
 * "Getting your day ready".
 *
 * It only covers real work: while it shows, the session loads (/auth/me, /meta/nav), then the first screen's data
 * (/api/today when the person lands there, primed for the page through lib/prefetch.js), the runtime config and the
 * first screen's code chunk. It leaves when that is done and at least 900 ms have passed (Full), and never stays past
 * 2.5 s. A tap or Esc skips it. Light: a 300 ms fade, no minimum. Off: no welcome at all (lib/arrival.js).
 * Shown once per sign-in (sessionStorage), never on a reload or token refresh.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import AuroraBackdrop from "@/components/ui/motion/AuroraBackdrop";
import LatticeLoader from "@/components/ui/motion/LatticeLoader";
import { dateLine, firstName, greeting, setWelcomeShowing, takeWelcome } from "@/lib/arrival";
import { useAuth } from "@/lib/auth";
import { useEffects } from "@/lib/effects";
import { roleLabel } from "@/lib/format";
import { landingPath } from "@/lib/landing";
import { prime, preloadRoute } from "@/lib/prefetch";
import { loadRuntimeConfig } from "@/lib/runtimeConfig";
import { useScrollLock } from "@/lib/scrollLock";
import { useFocusTrap } from "@/lib/focusTrap";

const MIN_MS = 900;
const CAP_MS = 2500;

export default function Welcome() {
  const { status, user, can, timezone } = useAuth();
  const { level } = useEffects();
  const [w, setW] = useState(null);
  const [leaving, setLeaving] = useState(false);
  const [workDone, setWorkDone] = useState(false);
  const shownAt = useRef(0);
  const started = useRef(false);
  const timers = useRef([]);
  useScrollLock(!!w);

  const later = (fn, ms) => { timers.current.push(setTimeout(fn, ms)); };
  const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };

  const leavingRef = useRef(false);
  const leave = useCallback(() => {
    if (leavingRef.current) return;
    leavingRef.current = true;
    setLeaving(true);
    // the fade-out (index.css .jb-welcome); a timer, never transitionend, so Off and odd browsers still finish
    later(() => { leavingRef.current = false; setW(null); setLeaving(false); setWorkDone(false); started.current = false; setWelcomeShowing(false); }, level === "full" ? 420 : 300);
  }, [level]);

  // a sign-in queued a welcome
  useEffect(() => {
    const take = () => {
      const t = takeWelcome();
      if (!t) return;
      clear();
      shownAt.current = performance.now();
      started.current = false;
      leavingRef.current = false;
      setLeaving(false);
      setWorkDone(false);
      setW(t);
      setWelcomeShowing(true);
    };
    take();
    window.addEventListener("jb:welcome", take);
    return () => { window.removeEventListener("jb:welcome", take); clear(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // hard cap
  useEffect(() => {
    if (!w) return undefined;
    const t = setTimeout(leave, CAP_MS);
    return () => clearTimeout(t);
  }, [w, leave]);

  // the real work: once the session is in, prefetch the first screen
  useEffect(() => {
    if (!w || started.current) return;
    // "anon" is the sign-in page's own state until the session lands; a session that never lands ends at the cap
    if (status === "error" || status === "mfa_setup") { leave(); return; }
    if (status !== "ready") return;
    started.current = true;
    const path = w.next && w.next !== "/" ? w.next.split("?")[0] : landingPath(user?.role_ids, can, user?.first_view);
    Promise.all([
      path === "/today" ? prime("/today") : null,
      loadRuntimeConfig(),
      preloadRoute(path),
    ]).finally(() => setWorkDone(true));
  }, [w, status, user, can, leave]);

  // leave when the work is done and the minimum has passed (Full only)
  useEffect(() => {
    if (!w || !workDone) return undefined;
    const rest = level === "full" ? Math.max(0, MIN_MS - (performance.now() - shownAt.current)) : 0;
    const t = setTimeout(leave, rest);
    return () => clearTimeout(t);
  }, [w, workDone, level, leave]);

  useEffect(() => {
    if (!w) return undefined;
    const onKey = (e) => { if (e.key === "Escape") { e.preventDefault(); leave(); } };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [w, leave]);

  // focus moves onto the greeting so a screen reader announces it (aria-modal); nothing behind it takes Tab
  const rootRef = useRef(null);
  useFocusTrap(rootRef, !!w, { initial: "root" });

  if (!w) return null;
  const tz = timezone || w.tz;
  const now = new Date();
  const name = firstName(user?.name || w.name);
  const roles = (user?.role_ids || w.role_ids || []).map(roleLabel).join(", ");
  const full = level === "full";

  return (
    <div ref={rootRef} role="dialog" aria-modal="true" aria-labelledby="welcome-title" data-testid="welcome" data-leaving={leaving || undefined}
         onClick={leave} className="outline-none jb-welcome jb-welcome-in board-glow fixed inset-0 z-[400] cursor-pointer select-none">
      <AuroraBackdrop />
      <div aria-hidden className="glass glass-flat absolute inset-0" />
      <div className="relative grid h-full place-items-center px-6 pb-[env(safe-area-inset-bottom)] pt-[env(safe-area-inset-top)]">
        <div className="flex flex-col items-center text-center">
          <div className="relative grid h-36 w-36 place-items-center">
            <span aria-hidden className={`jb-arrival-glow absolute -inset-10 rounded-full ${full ? "jb-glow-in" : ""}`} />
            <img src="/jb-logo.png" alt="JB Elite One" className={`relative h-24 w-24 rounded-full ${full ? "jb-logo-resolve" : ""}`} />
          </div>
          <h1 id="welcome-title" className={`mt-6 text-[30px] font-bold leading-tight tracking-tight text-white sm:text-[40px] ${full ? "jb-rise-in" : ""}`}>
            {greeting(now, tz)}{name ? `, ${name}` : ""}
          </h1>
          <p className={`mt-2 text-[15px] text-white/65 sm:text-[17px] ${full ? "jb-rise-in" : ""}`} data-testid="welcome-meta">
            {roles ? `${roles} · ` : ""}{dateLine(now, tz)}
          </p>
          <div className={`mt-8 ${full ? "jb-rise-in-late" : ""}`}>
            <LatticeLoader label="Getting your day ready" status={workDone ? "done" : "working"} showTimer={false} doneLabel="Ready in" />
          </div>
          <p className="mt-10 text-[12px] text-white/40">Tap or press Esc to skip</p>
        </div>
      </div>
    </div>
  );
}
