/**
 * Motion and effects (P21 H1): the one reader for how much the app may move. A person picks Auto (default), Full, Light
 * or Off in Account > Settings > Appearance; Auto resolves per device. The level lands on `html[data-effects]`
 * (full | light | off), which CSS follows (index.css, the PostCSS step in craco.config.js, Tailwind's motion-safe and
 * motion-reduce variants), and code asks `effectsLevel()` / `reducedMotion()` here instead of matchMedia.
 *
 *   Full   glass refracts (Chromium) or frosts, ambient backgrounds where offered, every motion
 *   Light  frosted blur on the two bars only, fades of 120 ms or less, no travel, no springs
 *   Off    solid surfaces, no animations or transitions, canvases never mounted, counters show the final value
 *
 * Auto, in order: the OS asks for reduced motion -> Light; Save-Data, deviceMemory <= 2 or hardwareConcurrency <= 4 ->
 * Light; a frame probe in the first 2 s after load whose median frame is over 24 ms -> Light, remembered in
 * localStorage.jb_effects_probe; otherwise Full.
 *
 * The choice is stored in users.prefs.effects (follows the person) and mirrored in localStorage.jb_effects so it applies
 * before sign-in and before /auth/me returns; public/index.html runs the same resolution before the first paint. The
 * compact menu (prefs.nav) and the admin background (prefs.background) are kept the same way.
 * Haptics and sounds are their own pref (lib/haptics.js); Off does not mute them.
 */
import { useCallback, useSyncExternalStore } from "react";
import { api, getToken } from "@/lib/api";

export const LEVELS = ["auto", "full", "light", "off"];
const KEY = "jb_effects";
const PROBE_KEY = "jb_effects_probe";
const PROBE_MS = 2000;
const SLOW_FRAME_MS = 24;

const hasWindow = typeof window !== "undefined";
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* private mode */ } },
};

/** The OS setting alone. Only haptics read it directly (they are their own pref); everything else asks reducedMotion(). */
export const osReducedMotion = () => hasWindow && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** A device that should not be asked for the full show: data saver on, little memory or few cores. */
export function lowEndDevice() {
  if (!hasWindow) return false;
  const n = window.navigator || {};
  if (n.connection?.saveData) return true;
  if (typeof n.deviceMemory === "number" && n.deviceMemory <= 2) return true;
  if (typeof n.hardwareConcurrency === "number" && n.hardwareConcurrency > 0 && n.hardwareConcurrency <= 4) return true;
  return false;
}

export const readPref = () => {
  const v = store.get(KEY);
  return LEVELS.includes(v) ? v : "auto";
};

/** auto | full | light | off -> full | light | off */
export function resolve(pref = readPref()) {
  if (pref === "full" || pref === "light" || pref === "off") return pref;
  if (osReducedMotion() || lowEndDevice()) return "light";
  if (store.get(PROBE_KEY) === "light") return "light";
  return "full";
}

const listeners = new Set();
const emit = () => listeners.forEach((fn) => fn());
const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };

function apply(level) {
  if (!hasWindow) return;
  const el = document.documentElement;
  if (el.dataset.effects !== level) el.dataset.effects = level;
}

/** The level in force right now: full | light | off. */
export function effectsLevel() {
  if (!hasWindow) return "full";
  const v = document.documentElement.dataset.effects;
  return v === "full" || v === "light" || v === "off" ? v : resolve();
}

/** True for Light and Off: keep the change, drop the travel. */
export const reducedMotion = () => effectsLevel() !== "full";
/** True only for Off: no motion at all, end states only. */
export const motionOff = () => effectsLevel() === "off";

let pref = readPref();
function refresh() {
  const next = resolve(pref);
  apply(next);
  emit();
}

/** Measure ~2 s of frames once per device while on Auto; a slow median drops this device to Light for good. */
function probe() {
  if (!hasWindow || pref !== "auto" || resolve("auto") !== "full" || store.get(PROBE_KEY)) return;
  // automated browsers run under load; their frames say nothing about the device (an E2E can force it)
  if (window.navigator?.webdriver && !store.get("jb_force_probe")) return;
  if (typeof window.requestAnimationFrame !== "function" || document.visibilityState === "hidden") return;
  const frames = [];
  let last = 0;
  const start = performance.now();
  const step = (t) => {
    if (last) frames.push(t - last);
    last = t;
    if (t - start < PROBE_MS) { window.requestAnimationFrame(step); return; }
    if (document.visibilityState === "hidden" || frames.length < 10) return;  // a backgrounded tab is not a slow one
    const sorted = frames.sort((a, b) => a - b);
    const median = sorted[Math.floor(sorted.length / 2)];
    store.set(PROBE_KEY, median > SLOW_FRAME_MS ? "light" : "full");
    if (median > SLOW_FRAME_MS) refresh();
  };
  window.requestAnimationFrame(step);
}

let started = false;
/** Called once at start-up (src/index.js): applies the level, follows the OS setting while on Auto, runs the probe. */
export function startEffects() {
  if (!hasWindow || started) return;
  started = true;
  refresh();
  window.matchMedia?.("(prefers-reduced-motion: reduce)")?.addEventListener?.("change", refresh);
  window.addEventListener("storage", (e) => {
    if (e.key === KEY) { pref = readPref(); refresh(); }
    else if (e.key === NAV_KEY || e.key === BG_KEY) emit();
  });
  if (document.readyState === "complete") setTimeout(probe, 200);
  else window.addEventListener("load", () => setTimeout(probe, 200), { once: true });
}

export function setEffectsPref(next, { save = true } = {}) {
  if (!LEVELS.includes(next)) return;
  pref = next;
  store.set(KEY, next);
  refresh();
  if (save && getToken()) api.patch("/auth/me/prefs", { effects: next }).catch(() => {});
}

/* ---------- the compact menu and the admin background: same mirror, no level of their own ---------- */

const NAV_KEY = "jb_nav_mode";
const BG_KEY = "jb_background";
export const NAV_MODES = ["normal", "compact"];
export const BACKGROUNDS = ["none", "dots", "fibers"];
export const readNav = () => (store.get(NAV_KEY) === "compact" ? "compact" : "normal");
export const readBackground = () => { const v = store.get(BG_KEY); return BACKGROUNDS.includes(v) ? v : "none"; };

export function setNavPref(next, { save = true } = {}) {
  if (!NAV_MODES.includes(next)) return;
  store.set(NAV_KEY, next);
  emit();
  if (save && getToken()) api.patch("/auth/me/prefs", { nav: next }).catch(() => {});
}

/** The API refuses a background for roles outside rule appearance_backgrounds; the caller shows that error. */
export async function setBackgroundPref(next, { save = true } = {}) {
  if (!BACKGROUNDS.includes(next)) return;
  if (save && getToken()) await api.patch("/auth/me/prefs", { background: next });
  store.set(BG_KEY, next);
  emit();
}

/** After /auth/me: the saved choices follow the person, so the server's wins over this browser's mirror. */
export function adoptEffectsPrefs(prefs, { backgrounds = false } = {}) {
  const p = prefs || {};
  if (LEVELS.includes(p.effects) && p.effects !== pref) setEffectsPref(p.effects, { save: false });
  if (NAV_MODES.includes(p.nav) && p.nav !== readNav()) setNavPref(p.nav, { save: false });
  const bg = backgrounds && BACKGROUNDS.includes(p.background) ? p.background : "none";
  if (bg !== readBackground()) { store.set(BG_KEY, bg); emit(); }
}

/* ---------- React ---------- */

const snapshot = () => `${pref}|${effectsLevel()}|${readNav()}|${readBackground()}`;
const serverSnapshot = () => "auto|full|normal|none";

/**
 * { pref, level, reduced, off, nav, background, setPref, setNav, setBackground }. Components read this to render their
 * end state under Light and Off.
 */
export function useEffects() {
  const snap = useSyncExternalStore(subscribe, snapshot, serverSnapshot);
  const [p, level, nav, background] = snap.split("|");
  const setPref = useCallback((v) => setEffectsPref(v), []);
  const setNav = useCallback((v) => setNavPref(v), []);
  const setBackground = useCallback((v) => setBackgroundPref(v), []);
  return { pref: p, level, reduced: level !== "full", off: level === "off", nav, background, setPref, setNav, setBackground };
}

/** Test helper: force a level without touching storage. */
export function __setLevelForTests(level) {
  pref = level;
  apply(level === "auto" ? resolve("auto") : level);
  emit();
}
