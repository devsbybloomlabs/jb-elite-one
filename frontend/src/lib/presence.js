/** P11.1 presence: a heartbeat while the tab is visible, and a shared map of who is online or clocked in. */
import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

const BEAT_MS = 60000;

/** Tell the server this person is here, every minute while the tab is visible. */
export function usePresenceHeartbeat(enabled) {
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
  useEffect(() => {
    if (!key) return undefined;
    let live = true;
    const load = () => api.get("/activity/presence", { params: { ids: key } })
      .then((r) => live && setMap(Object.fromEntries(r.data.items.map((p) => [p.id, p])))).catch(() => {});
    load();
    const t = setInterval(load, BEAT_MS);
    return () => { live = false; clearInterval(t); };
  }, [key]);
  return map;
}

export const STATE_LABEL = { online: "Online", clocked_in: "Clocked in", away: "Away", offline: "Offline" };
