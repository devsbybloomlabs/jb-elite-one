/** P11.1 presence: a heartbeat while the tab is visible, and a shared map of who is online or clocked in. */
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useLive, useLiveConnection } from "@/lib/live";

const BEAT_MS = 60000;

/** Tell the server this person is here, every minute while the tab is visible. */
export function usePresenceHeartbeat(enabled) {
  useLiveConnection(enabled);  // the shell mounts this once, so the live stream (P18A) opens and closes with it
  useEffect(() => {
    if (!enabled) return undefined;
    const beat = () => { if (document.visibilityState === "visible" && navigator.onLine) api.post("/activity/presence", { via: "web" }).catch(() => {}); };
    beat();
    const t = setInterval(beat, BEAT_MS);
    document.addEventListener("visibilitychange", beat);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", beat); };
  }, [enabled]);
}

export const PresenceCtx = createContext({});
export const usePresenceOf = (id) => useContext(PresenceCtx)[id];

/** Presence for a list of user ids, refreshed every minute. Returns { [id]: row }. */
export function usePresence(ids) {
  const key = [...new Set(ids.filter(Boolean))].sort().join(",");
  const [map, setMap] = useState({});
  const loader = useRef(null);
  useEffect(() => {
    if (!key) return undefined;
    let live = true;
    const load = () => api.get("/activity/presence", { params: { ids: key } })
      .then((r) => live && setMap(Object.fromEntries(r.data.items.map((p) => [p.id, p])))).catch(() => {});
    loader.current = load;
    load();
    const t = setInterval(load, BEAT_MS);
    return () => { live = false; loader.current = null; clearInterval(t); };
  }, [key]);
  usePresenceLive(() => loader.current?.());
  return map;
}

export const STATE_LABEL = { online: "Online", clocked_in: "Clocked in", away: "Away", offline: "Offline" };

/** Run `fn` (soon, once) when someone comes online, clocks in or out, or the live stream reconnects. */
export function usePresenceLive(fn) {
  const timer = useRef(null);
  const latest = useRef(fn);
  latest.current = fn;
  useLive(["presence", "resync"], () => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => latest.current?.(), 400);  // a burst of changes becomes one refresh
  });
  useEffect(() => () => clearTimeout(timer.current), []);
}
