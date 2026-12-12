/**
 * One clock for the whole app (P14B). The top bar button, the Home card and the attendance page all read this state and
 * call `begin("in" | "out")`. When the role needs no photo it is one tap: the browser's location is added if it answers
 * quickly, and the request goes through the offline outbox. When the capture rule wants a photo, the privacy notice is
 * still to be accepted, or the server asks for a reason (outside the office area), the capture sheet opens instead.
 * P22: every clock-in and clock-out first asks "Confirm it's you" (passkey or password, rule `clock_reauth`); with no
 * connection the person may go on, and the clock saves offline flagged for HR.
 */
import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { geoPermission, locateChecked } from "@/lib/geo";
import { sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";
import { cue } from "@/lib/haptics";
import { useAuth } from "@/lib/auth";
import ClockDialog from "@/components/attendance/ClockDialog";
import DayGate from "@/components/attendance/DayGate";
import { confirmItsYou, isReauthError, stepUpHeaders } from "@/lib/stepup";

/** "Confirm it's you" before a clock: a step-up token, "" (offline, go on) or null (cancelled). */
export function askClockStepUp(action, state) {
  return confirmItsYou({
    purpose: "clock", passkeys: state?.reauth?.passkeys,
    title: action === "in" ? "Confirm it's you to clock in" : "Confirm it's you to clock out",
    reason: "Use your passkey or enter your password, so nobody else can clock you in or out on this device.",
  });
}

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
  const [dialog, setDialog] = useState(null); // { action, note, stepUp, eodSeen }
  const [gate, setGate] = useState(null);     // P23 SOP checks: { type: "plan" | "eod", action, items }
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

  const begin = useCallback(async (action, opts = {}) => {
    if (!state || busy) return;
    if (state.pending && ((action === "in" && state.time_in) || (action === "out" && state.time_out))) return; // already saved offline
    // P23 SOP JBE-ADM-008: plan the day before clocking in, check the day before clocking out (both soft). Asked
    // before "Confirm it's you", whose check only lasts a few minutes.
    if (action === "in" && !opts.planOk && state.itinerary_first === "nudge" && state.itinerary && !state.itinerary.submitted_at) {
      setGate({ type: "plan", action, items: state.itinerary.items || 0 });
      return false;
    }
    if (action === "out" && !opts.eodSeen && state.eod_check) { setGate({ type: "eod", action }); return false; }
    const eodSeen = action === "out" && !!opts.eodSeen;
    let stepUp = "";
    if (state.reauth?.required) {  // P22: confirm it's you before anything else
      stepUp = await askClockStepUp(action, state);
      if (stepUp === null) return false;  // cancelled
    }
    if (action === "in" ? state.photo_required : state.photo_required_out) { setDialog({ action, stepUp, eodSeen }); return; }
    const perm = await geoPermission();
    const mustAsk = window.isSecureContext && !!navigator.geolocation && (perm === "prompt" || perm === "unknown");
    // the first time, say why before the browser asks; or when the role needs a location that is blocked, show how to turn it on
    if (action === "in" && ((mustAsk && !localStorage.getItem("jb_geo_explained")) || (state.location_required && perm !== "granted"))) { setDialog({ action, stepUp }); return; }
    setBusy(true);
    try {
      let g = {};
      if (perm !== "denied") {
        try { g = await withTimeout(locateChecked(), 6000); } catch { /* the one tap never waits long for a location */ }
      }
      // outside the office area and a reason is required: open the sheet now instead of sending a request that fails with 422
      if (action === "in" && g.lat != null && state.fence_reason_required) {
        const out = await withTimeout(api.post("/geofences/check", { lat: g.lat, lng: g.lng, accuracy_m: g.accuracy_m }).then((x) => x.data), 4000).catch(() => null);
        if (out?.fenced && out.inside === false) { setDialog({ action, stepUp }); return; }
      }
      const send = (tok) => sendOrQueue({ label: action === "in" ? "Clock in" : "Clock out", path: "/hr/me/clock",
        kind: "clock", local: { action }, headers: stepUpHeaders(tok),
        form: { action, via: "web", captured_at: new Date().toISOString(), ...g, ...(tok ? { step_up: tok } : {}), ...(eodSeen ? { eod_seen: true } : {}) } });
      let r;
      try {
        r = await send(stepUp);
      } catch (e) {
        if (!isReauthError(e)) throw e;
        const again = await askClockStepUp(action, state);  // expired or the rule just switched on: ask once more
        if (again === null) return false;
        r = await send(again);
      }
      if (r.queued) toast.message(`Saved offline. Your clock-${action} will send with this time when you are back online.`);
      else {
        cue("clock");
        // SOP: "verify that the clock-in was successfully recorded": say the time and the place that were saved
        const place = r.data?.clock_geo?.place;
        const at = r.data?.[action === "in" ? "time_in" : "time_out"];
        const when = at ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(at)) : "";
        toast.success(`${action === "in" ? "Clocked in" : "Clocked out"}${when ? ` at ${when}` : ""}`, { description: g.lat == null ? "No location was saved." : place || undefined });
      }
      await changed();
      flashDone(action);
      return true;  // P21 H1: the clock card's SlideCommit shows its Done pill only for a clock-in that went through
    } catch (e) {
      const code = e?.response?.status;
      if (isReauthError(e)) toast.error(errorText(e));
      else if (code === 428 || code === 422) setDialog({ action, stepUp, eodSeen, note: code === 428 ? "Read and accept the privacy notice to continue." : errorText(e) });
      else { toast.error(errorText(e)); if (code === 409) changed(); }
    } finally {
      setBusy(false);
    }
  }, [state, busy, changed, flashDone]);

  // the installed app's "Clock in" shortcut (manifest.json) opens /home?clock=in: start the clock once it has loaded
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    if (!state || !new URLSearchParams(search).has("clock")) return;
    navigate(pathname, { replace: true });
    if (state.has_employee && state.status !== "leave" && !state.time_in) begin("in");
  }, [state, search]); // eslint-disable-line react-hooks/exhaustive-deps

  const minutesIn = useMemo(() => (state?.time_in ? minutesBetween(state.time_in, state.time_out) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state?.time_in, state?.time_out, tick]);
  const value = useMemo(() => ({ state, busy, done, begin, reload: changed, version, minutesIn }), [state, busy, done, begin, changed, version, minutesIn]);
  const dialogDone = useCallback(async () => { const a = dialog?.action; await changed(); if (a) flashDone(a); }, [dialog, changed, flashDone]);

  return createElement(Ctx.Provider, { value },
    children,
    state?.has_employee && createElement(ClockDialog, {
      open: !!dialog, onOpenChange: (o) => !o && setDialog(null), action: dialog?.action || "in", user, note: dialog?.note,
      photoRequired: dialog?.action === "out" ? !!state.photo_required_out : !!state.photo_required, privacy: state.privacy,
      eodSeen: !!dialog?.eodSeen,
      fenceReasonRequired: state.fence_reason_required, locationRequired: !!state.location_required, onDone: dialogDone,
      stepUp: dialog?.stepUp || "", reauth: state.reauth,
    }),
    createElement(DayGate, {
      gate, onClose: () => setGate(null),
      onContinue: () => { const g = gate; setGate(null); begin(g.action, g.type === "plan" ? { planOk: true } : { eodSeen: true }); },
    }));
}

export const useClock = () => useContext(Ctx);

/* PLAT-3, SALES-3, FIN-18 (P21 H2): one clock-in prompt on screen. While a page's own clock-in prompt is on screen (the
   Home clock card, the "Clock in" shortcut on /today), the top-bar Clock in button steps aside; it comes back as soon as
   the prompt scrolls away, and on every other page. A prompt reports itself with `useClockPromptRef()` (an
   IntersectionObserver); the button reads `useClockPromptShown()`. */
const shownPrompts = new Set();
const promptSubs = new Set();
let promptShown = false;
function markPrompt(el, on) {
  if (on) shownPrompts.add(el); else shownPrompts.delete(el);
  const next = shownPrompts.size > 0;
  if (next === promptShown) return;
  promptShown = next;
  promptSubs.forEach((f) => f());
}
const subscribePrompt = (f) => { promptSubs.add(f); return () => promptSubs.delete(f); };
export const useClockPromptShown = () => useSyncExternalStore(subscribePrompt, () => promptShown, () => false);

/** A callback ref for a clock-in prompt: it follows the element as it mounts, unmounts or swaps. The strip under the
 *  phone's top bar counts as off screen, so the top-bar button returns once the prompt has scrolled under it. */
export function useClockPromptRef() {
  const io = useRef(null);
  const node = useRef(null);
  const drop = () => { io.current?.disconnect(); io.current = null; if (node.current) markPrompt(node.current, false); node.current = null; };
  useEffect(() => drop, []);
  return useCallback((el) => {
    drop();
    if (!el || typeof IntersectionObserver !== "function") return;
    node.current = el;
    io.current = new IntersectionObserver(([e]) => markPrompt(el, e.isIntersecting), { rootMargin: "-64px 0px 0px 0px", threshold: 0.6 });
    io.current.observe(el);
  }, []);
}
