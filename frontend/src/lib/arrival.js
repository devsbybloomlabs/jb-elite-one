/**
 * Arrival (P21 G): the welcome after each sign-in and the first-login onboarding.
 *
 * Welcome: the sign-in page calls `queueWelcome(user, tz)` just before it starts the session. The flag lives in
 * sessionStorage and is taken once, so a reload or a token refresh never shows it again; Off shows none; automated
 * browsers (navigator.webdriver, the E2E suite) never see it unless localStorage.jb_force_welcome is set.
 *
 * Onboarding: due until `prefs.onboarding` has `done_at` or `skipped`. Automated browsers skip it unless
 * localStorage.jb_force_onboarding is set. `openOnboarding()` replays it from the Me sheet or Help Desk.
 */
import { useSyncExternalStore } from "react";
import { effectsLevel } from "@/lib/effects";

const WELCOME_KEY = "jb_welcome";
const ss = {
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { if (v == null) sessionStorage.removeItem(k); else sessionStorage.setItem(k, v); } catch { /* private mode */ } },
};
const ls = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const automated = () => typeof navigator !== "undefined" && !!navigator.webdriver;

export const DEFAULT_TZ = "Asia/Manila";

/** Whether a welcome may show at all in this browser right now. */
export function welcomeAllowed() {
  if (automated() && !ls("jb_force_welcome")) return false;
  return effectsLevel() !== "off";
}

/** Sign-in succeeded: show the welcome once for this sign-in. */
export function queueWelcome(user, timezone, next = "/") {
  if (!welcomeAllowed()) return;
  ss.set(WELCOME_KEY, JSON.stringify({ name: user?.name || "", role_ids: user?.role_ids || [], tz: timezone || DEFAULT_TZ, next, at: Date.now() }));
  window.dispatchEvent(new Event("jb:welcome"));
}

/** Take the queued welcome (once). Stale ones (over a minute old, such as a reload long after) are dropped. */
export function takeWelcome() {
  const raw = ss.get(WELCOME_KEY);
  ss.set(WELCOME_KEY, null);
  if (!raw) return null;
  try {
    const w = JSON.parse(raw);
    return Date.now() - (w.at || 0) < 60000 ? w : null;
  } catch { return null; }
}

// whether the welcome is on screen: onboarding waits for it to leave
let showing = false;
const subs = new Set();
export function setWelcomeShowing(v) { showing = !!v; subs.forEach((fn) => fn()); }
export const useWelcomeShowing = () => useSyncExternalStore((fn) => { subs.add(fn); return () => subs.delete(fn); }, () => showing, () => false);

/** "Good morning" etc. by the hour in the company's timezone. */
export function greeting(date = new Date(), tz = DEFAULT_TZ) {
  let h;
  try { h = Number(new Intl.DateTimeFormat("en-US", { hour: "numeric", hourCycle: "h23", timeZone: tz }).format(date)); } catch { h = date.getHours(); }
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

/** "Thursday, 10 December" in the company's timezone. */
export function dateLine(date = new Date(), tz = DEFAULT_TZ) {
  try { return new Intl.DateTimeFormat("en-PH", { weekday: "long", day: "numeric", month: "long", timeZone: tz }).format(date); } catch { return date.toDateString(); }
}

export const firstName = (name) => (name || "").trim().split(/\s+/)[0] || "";

// the sign-in page's demo accounts by department, leadership first (accounts with no department are the leadership ones)
const DEPT_ORDER = ["Leadership", "Sales", "Service", "Purchasing", "Logistics", "Finance", "HR"];

export function groupByDepartment(items) {
  const groups = new Map();
  for (const u of items || []) {
    const d = u.department || "Leadership";
    if (!groups.has(d)) groups.set(d, []);
    groups.get(d).push(u);
  }
  const rank = (d) => { const i = DEPT_ORDER.indexOf(d); return i < 0 ? DEPT_ORDER.length : i; };
  return [...groups.entries()].sort((a, b) => rank(a[0]) - rank(b[0]) || a[0].localeCompare(b[0]));
}

/* ---------- onboarding ---------- */

export const CHAPTERS = 5;

/** True while the person has neither finished nor skipped onboarding (and this is not an automated browser). */
export function onboardingDue(user) {
  if (!user?.id) return false;
  if (automated() && !ls("jb_force_onboarding")) return false;
  const ob = user.prefs?.onboarding || {};
  return !ob.done_at && !ob.skipped;
}

/** Open onboarding from anywhere (the Me sheet, Help Desk): a replay starts at chapter 1. */
// A replay asked for before the host is listening (a cold load of /help?welcome=1: the page's effect runs before the
// shell's) waits here and the host takes it when it mounts.
let pendingReplay = false;
export const openOnboarding = () => { pendingReplay = true; window.dispatchEvent(new Event("jb:onboarding")); };
export const takeOnboardingReplay = () => { const p = pendingReplay; pendingReplay = false; return p; };
