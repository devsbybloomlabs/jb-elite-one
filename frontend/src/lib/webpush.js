/**
 * Web push for the installed app and browsers (P18B). The server's VAPID public key arrives with the runtime config.
 * `useWebPush()` says whether the browser can do it, whether it is already on, and whether now is a good moment to ask:
 * never on a first visit; after the app is installed, or once the person has an approval or an assignment waiting.
 * iPhone and iPad only allow it from the home-screen app, so there the card explains how to install first.
 */
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { getRuntime, useRuntime } from "@/lib/runtimeConfig";

const SNOOZE_KEY = "jb_push_snooze";
const VISITS_KEY = "jb_visits";
const SNOOZE_DAYS = 14;

const standalone = () => {
  try { return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true; } catch { return false; }
};
const onIos = () => /iPhone|iPad|iPod/.test(navigator.userAgent || "") || (/Macintosh/.test(navigator.userAgent || "") && navigator.maxTouchPoints > 1);

export const pushSupported = () =>
  typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

/** Count each browser session once, so a first visit can be told apart from a return. */
function countVisit() {
  try {
    if (sessionStorage.getItem("jb_visit_counted")) return Number(localStorage.getItem(VISITS_KEY) || 1);
    sessionStorage.setItem("jb_visit_counted", "1");
    const n = Number(localStorage.getItem(VISITS_KEY) || 0) + 1;
    localStorage.setItem(VISITS_KEY, String(n));
    return n;
  } catch { return 1; }
}

const snoozed = () => {
  try { return Date.now() < Number(localStorage.getItem(SNOOZE_KEY) || 0); } catch { return false; }
};

const keyBytes = (b64) => {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
};

async function registration() {
  return (await navigator.serviceWorker.getRegistration("/")) || (await navigator.serviceWorker.ready);
}

async function sendToServer(sub) {
  const j = sub.toJSON();
  await api.post("/devices/web-push", { endpoint: j.endpoint, keys: { p256dh: j.keys.p256dh, auth: j.keys.auth }, user_agent: navigator.userAgent.slice(0, 280) });
}

/** Subscribe this browser (permission must already be granted) and tell the server. */
export async function subscribePush() {
  const key = getRuntime().vapidKey;
  if (!pushSupported() || !key) return false;
  const reg = await registration();
  let sub = await reg.pushManager.getSubscription();
  if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) });
  await sendToServer(sub);
  return true;
}

export async function unsubscribePush() {
  if (!pushSupported()) return;
  const sub = await (await registration()).pushManager.getSubscription();
  if (!sub) return;
  try { await api.delete("/devices/web-push", { data: { endpoint: sub.endpoint } }); } catch { /* the server drops dead ones itself */ }
  await sub.unsubscribe();
}

/** Ask the browser, then subscribe. Returns "granted", "denied" or "default". */
export async function enablePush() {
  const res = await Notification.requestPermission();
  if (res === "granted") await subscribePush();
  return res;
}

export function snoozePrompt() {
  try { localStorage.setItem(SNOOZE_KEY, String(Date.now() + SNOOZE_DAYS * 86400000)); } catch { /* private mode */ }
}

/**
 * `ready`: the moment is right to show the card. `needsInstall`: iPhone or iPad outside the home-screen app.
 * `hasReason`: pass true once there is an approval or assignment waiting (Home knows from its summary).
 */
export function useWebPush(hasReason = false) {
  const { vapidKey } = useRuntime();
  const [perm, setPerm] = useState(() => (pushSupported() ? Notification.permission : "unsupported"));
  const [visits] = useState(countVisit);
  const [hidden, setHidden] = useState(snoozed);
  const installed = standalone();
  const ios = onIos();

  // already allowed: quietly keep this browser's subscription registered for the signed-in person
  useEffect(() => {
    if (perm === "granted" && vapidKey) subscribePush().catch(() => {});
  }, [perm, vapidKey]);

  const enable = useCallback(async () => { const r = await enablePush(); setPerm(r); return r; }, []);
  const later = useCallback(() => { snoozePrompt(); setHidden(true); }, []);

  const needsInstall = ios && !installed;
  const eligible = !!vapidKey && ((pushSupported() && perm === "default") || needsInstall);
  const moment = visits >= 2 && (installed || hasReason);
  return { perm, needsInstall, enable, later, ready: eligible && moment && !hidden };
}
