/**
 * One clock for the whole app (P14B). The top bar button, the Home card and the attendance page all read this state and
 * call `begin("in" | "out")`. When the role needs no photo it is one tap: the browser's location is added if it answers
 * quickly, and the request goes through the offline outbox. When the capture rule wants a photo, the privacy notice is
 * still to be accepted, or the server asks for a reason (outside the office area), the capture sheet opens instead.
 */
import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { geoPermission, locateChecked } from "@/lib/geo";
import { sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";
import { cue } from "@/lib/haptics";
import { useAuth } from "@/lib/auth";
import ClockDialog from "@/components/attendance/ClockDialog";

const Ctx = createContext({ state: null, busy: false, done: null, begin: () => {}, reload: () => {}, version: 0, minutesIn: null });

/** Whole minutes between the clock-in and now (or the clock-out). */
export function minutesBetween(from, to) {
  if (!from) return null;
  return Math.max(0, Math.floor(((to ? new Date(to) : new Date()) - new Date(from)) / 60000));
}

/** "3h 12m", "45m" or "under a minute". */
export function fmtMinutes(min) {
  if (min == null) return "";
  if (min < 1) return "under a minute";
  const h = Math.floor(min / 60), m = min % 60;
  return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m`;
}

const withTimeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error("slow")), ms))]);

export function ClockProvider({ children }) {
  const { user } = useAuth();
  const [server, setServer] = useState(null);
  const [version, setVersion] = useState(0);
  const [dialog, setDialog] = useState(null); // { action, note }
  const [busy, setBusy] = useState(false);
  // "in" or "out" for a moment after a clock change lands, so the card and top bar can show the success tick
  const [done, setDone] = useState(null);
  const doneTimer = useRef(0);
  const flashDone = useCallback((action) => {
    clearTimeout(doneTimer.current);
    setDone(action);
    doneTimer.current = setTimeout(() => { if (live.current) setDone(null); }, 1800);
  }, []);
  const [tick, setTick] = useState(0);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);

  const reload = useCallback(async () => {
    try {
      const r = await api.get("/hr/me/clock");
      if (live.current) setServer(r.data);
    } catch { /* keep the last state; offline */ }
  }, []);

  // P20: what was clocked offline shows at once, with the time it was done, until it is delivered
  const queued = usePending("clock");
  const pending = useMemo(() => queued.filter((it) => it.status !== "failed"), [queued]);
  const state = useMemo(() => {
    if (!server || !pending.length) return server;
    const out = { ...server, pending: true };
    pending.forEach((it) => {
      if (it.local?.action === "in") { out.time_in = it.captured_at; out.time_out = null; } else out.time_out = it.captured_at;
    });
    return out;
  }, [server, pending]);

  useEffect(() => {
    reload();
    const onFocus = () => document.visibilityState === "visible" && reload();
    document.addEventListener("visibilitychange", onFocus);
    const t = setInterval(() => setTick((n) => n + 1), 30000);
    return () => { document.removeEventListener("visibilitychange", onFocus); clearInterval(t); };
  }, [reload]);

  const changed = useCallback(async () => { await reload(); setVersion((v) => v + 1); }, [reload]);
  useSentRefresh("clock", changed);

  const begin = useCallback(async (action) => {
    if (!state || busy) return;
    if (state.pending && ((action === "in" && state.time_in) || (action === "out" && state.time_out))) return; // already saved offline
    if (action === "in" && state.photo_required) { setDialog({ action }); return; }
    const perm = await geoPermission();
    const mustAsk = window.isSecureContext && !!navigator.geolocation && (perm === "prompt" || perm === "unknown");
    // the first time, say why before the browser asks; or when the role needs a location that is blocked, show how to turn it on
    if (action === "in" && ((mustAsk && !localStorage.getItem("jb_geo_explained")) || (state.location_required && perm !== "granted"))) { setDialog({ action }); return; }
    setBusy(true);
    try {
      let g = {};
      if (perm !== "denied") {
        try { g = await withTimeout(locateChecked(), 6000); } catch { /* the one tap never waits long for a location */ }
      }
      // outside the office area and a reason is required: open the sheet now instead of sending a request that fails with 422
      if (action === "in" && g.lat != null && state.fence_reason_required) {
        const out = await withTimeout(api.post("/geofences/check", { lat: g.lat, lng: g.lng, accuracy_m: g.accuracy_m }).then((x) => x.data), 4000).catch(() => null);
        if (out?.fenced && out.inside === false) { setDialog({ action }); return; }
      }
      const r = await sendOrQueue({ label: action === "in" ? "Clock in" : "Clock out", path: "/hr/me/clock",
        kind: "clock", local: { action }, form: { action, via: "web", captured_at: new Date().toISOString(), ...g } });
      if (r.queued) toast.message(`Saved offline. Your clock-${action} will send with this time when you are back online.`);
      else { cue("clock"); toast.success(action === "in" ? "Clocked in" : "Clocked out", g.lat == null ? { description: "No location was saved." } : undefined); }
      await changed();
      flashDone(action);
      return true;  // P21 H1: the clock card's SlideCommit shows its Done pill only for a clock-in that went through
    } catch (e) {
      const code = e?.response?.status;
      if (code === 428 || code === 422) setDialog({ action, note: code === 428 ? "Read and accept the privacy notice to continue." : errorText(e) });
      else { toast.error(errorText(e)); if (code === 409) changed(); }
    } finally {
      setBusy(false);
    }
  }, [state, busy, changed, flashDone]);

  const minutesIn = useMemo(() => (state?.time_in ? minutesBetween(state.time_in, state.time_out) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state?.time_in, state?.time_out, tick]);
  const value = useMemo(() => ({ state, busy, done, begin, reload: changed, version, minutesIn }), [state, busy, done, begin, changed, version, minutesIn]);
  const dialogDone = useCallback(async () => { const a = dialog?.action; await changed(); if (a) flashDone(a); }, [dialog, changed, flashDone]);

  return createElement(Ctx.Provider, { value },
    children,
    state?.has_employee && createElement(ClockDialog, {
      open: !!dialog, onOpenChange: (o) => !o && setDialog(null), action: dialog?.action || "in", user, note: dialog?.note,
      photoRequired: dialog?.action === "in" && state.photo_required, privacy: state.privacy,
      fenceReasonRequired: state.fence_reason_required, locationRequired: !!state.location_required, onDone: dialogDone,
    }));
}

export const useClock = () => useContext(Ctx);
