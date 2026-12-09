/**
 * Install JB Elite One as an app on a phone (P15). One shared store so the card, the account menu and the bottom bar agree.
 *  - Chrome and Android fire `beforeinstallprompt` (only over https or localhost): we keep the event and show a real Install button.
 *  - iPhone and iPad Safari never fire it, so we show the Share, then Add to Home Screen steps.
 *  - Nothing is offered once the app runs from the home screen (display-mode: standalone), or after the person dismisses the card.
 */
import { useEffect, useSyncExternalStore } from "react";

const KEY = "jb_install_dismissed";
let deferred = null;
let installed = false;
const listeners = new Set();
let snapshot = null;

const standalone = () => {
  try {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  } catch { return false; }
};
const isIos = () => {
  const ua = navigator.userAgent || "";
  return /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
};
const readDismissed = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };

function compute() {
  const ios = isIos();
  const done = installed || standalone();
  const next = {
    ios,
    installed: done,
    canPrompt: !!deferred && !done,
    // the iOS steps work everywhere; the Android button only exists once the browser has offered the prompt
    available: !done && (ios || !!deferred),
    dismissed: readDismissed(),
  };
  const prev = snapshot;
  if (prev && Object.keys(next).every((k) => prev[k] === next[k])) return prev;
  snapshot = next;
  return next;
}
const emit = () => { compute(); listeners.forEach((l) => l()); };

let wired = false;
function wire() {
  if (wired || typeof window === "undefined") return;
  wired = true;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; emit(); });
  window.addEventListener("appinstalled", () => { installed = true; deferred = null; emit(); });
  try { window.matchMedia("(display-mode: standalone)").addEventListener("change", emit); } catch { /* old browser */ }
}
// start listening as soon as this module loads: the browser may fire the prompt before any component mounts
wire();

const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l); };
const getSnapshot = () => snapshot || compute();

export async function promptInstall() {
  if (!deferred) return "unavailable";
  const e = deferred;
  deferred = null;
  emit();
  try {
    await e.prompt();
    const { outcome } = await e.userChoice;
    if (outcome === "accepted") { installed = true; emit(); }
    return outcome;
  } catch { return "dismissed"; }
}

export function dismissInstall() {
  try { localStorage.setItem(KEY, "1"); } catch { /* private mode */ }
  emit();
}

/** Bring the card back after it was dismissed (the account menu's Install row on iPhone). */
export function reopenInstall() {
  try { localStorage.removeItem(KEY); } catch { /* private mode */ }
  emit();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

export function useInstall() {
  const s = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  useEffect(() => { emit(); }, []);
  return s;
}
