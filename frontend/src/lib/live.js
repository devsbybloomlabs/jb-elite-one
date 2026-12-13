/**
 * Live updates (P18A): one server-sent events connection for the whole signed-in app (GET /api/events/stream).
 * It reconnects with a growing wait after a drop, pauses while the tab is hidden (a hidden tab does not need the
 * stream and catches up when it is shown again), and tells pages when it has been away so they can refresh.
 *
 *   useLive("post", (e) => ...)            runs for each event of that type (a string or a list of types)
 *   useLive(["approval"], reload)           refresh a list when an approval changes
 *   useLiveState()                          "live" | "connecting" | "off"
 */
import { useEffect, useRef, useSyncExternalStore } from "react";
import { API, getMediaToken, getToken, refreshMediaToken } from "@/lib/api";

const TYPES = ["post", "comment", "reaction", "approval", "notification", "presence", "connect_message"];
const handlers = new Map();   // type -> Set(fn)
const stateListeners = new Set();
let source = null;
let wait = 1000;
let retry = null;
let state = "off";
let hadConnection = false;
let users = 0;

const setState = (s) => { if (s !== state) { state = s; stateListeners.forEach((l) => l()); } };
const emit = (type, data) => handlers.get(type)?.forEach((fn) => { try { fn(data); } catch { /* one listener never breaks another */ } });

function close() {
  clearTimeout(retry);
  retry = null;
  source?.close();
  source = null;
}

function open() {
  if (source || !users || !getToken() || document.visibilityState === "hidden") return;
  if (!getMediaToken()) {  // the stream URL carries the short media token, never the access token
    setState("connecting");
    refreshMediaToken().then(() => open(), () => { retry = setTimeout(open, wait); wait = Math.min(wait * 2, 30000); });
    return;
  }
  setState("connecting");
  const es = new EventSource(`${API}/events/stream?token=${encodeURIComponent(getMediaToken())}`);
  source = es;
  es.addEventListener("hello", () => {
    wait = 1000;
    setState("live");
    if (hadConnection) emit("resync", {});   // anything may have happened while we were away
    hadConnection = true;
  });
  TYPES.forEach((t) => es.addEventListener(t, (e) => { try { emit(t, JSON.parse(e.data)); } catch { /* ignore a bad frame */ } }));
  es.onerror = () => {
    // the browser retries by itself on a network blip, but not after the server ended the stream or refused it
    es.close();
    if (source === es) source = null;
    setState("connecting");
    clearTimeout(retry);
    retry = setTimeout(open, wait);
    wait = Math.min(wait * 2, 30000);
  };
}

function visibility() {
  if (document.visibilityState === "hidden") { close(); setState("off"); } else open();
}

function start() {
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("online", open);
  open();
}

function stop() {
  document.removeEventListener("visibilitychange", visibility);
  window.removeEventListener("online", open);
  close();
  hadConnection = false;
  setState("off");
}

/** Keep the stream open while the app shell is mounted. Call once, near the top of the signed-in app. */
export function useLiveConnection(enabled = true) {
  useEffect(() => {
    if (!enabled) return undefined;
    users += 1;
    if (users === 1) start();
    return () => { users -= 1; if (users === 0) stop(); };
  }, [enabled]);
}

/** Run `fn` for each event of `types` while the component is mounted. "resync" fires after a reconnect. */
export function useLive(types, fn) {
  const latest = useRef(fn);
  latest.current = fn;
  const key = [].concat(types).join(",");
  useEffect(() => {
    const list = key.split(",");
    const run = (d) => latest.current(d);
    list.forEach((t) => { if (!handlers.has(t)) handlers.set(t, new Set()); handlers.get(t).add(run); });
    return () => list.forEach((t) => handlers.get(t)?.delete(run));
  }, [key]);
}

const subscribe = (l) => { stateListeners.add(l); return () => stateListeners.delete(l); };
export const useLiveState = () => useSyncExternalStore(subscribe, () => state, () => "off");

/** For plain modules (not components): listen to a type until the returned function is called. */
export function onLive(type, fn) {
  if (!handlers.has(type)) handlers.set(type, new Set());
  handlers.get(type).add(fn);
  return () => handlers.get(type)?.delete(fn);
}
