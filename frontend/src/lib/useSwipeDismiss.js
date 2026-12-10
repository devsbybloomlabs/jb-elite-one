/**
 * Swipe to dismiss for every sheet and side panel (P17A). One implementation: the element follows the finger on a GPU
 * transform, release decides by distance and speed, then it either flies off (and `onDismiss` runs) or springs back.
 *
 *   const { setNode, setOverlay, handleProps } = useSwipeDismiss({ side: "bottom", onDismiss: () => setOpen(false) });
 *
 * - `side` is the edge the sheet is attached to; the swipe goes toward that edge (down for bottom, left for left...).
 * - A bottom sheet follows the finger from anywhere inside it unless something inside is scrolled down, in which case the
 *   gesture stays with the scroll. The handle (spread `handleProps` on it) always drags.
 * - Touch uses native listeners (touchmove must be non-passive to stop the page scrolling under the finger); a mouse can
 *   drag the handle too.
 * - `shouldDismiss` (optional) can veto a release that would close, e.g. a form with typed input; `onBlocked` then runs
 *   after the sheet springs back, so the caller can ask what to do.
 * - The element is marked `data-swiped` when it leaves this way so its CSS exit animation is skipped (it is already gone).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { reducedMotion } from "@/lib/effects";
import { SPRING as SPRING_DEF } from "@/lib/motion";

const SPRING = SPRING_DEF.curve;  // the one spring for sheets (lib/motion.js)
const LOCK = 8;            // px before we decide which way a gesture goes
const FLING = 0.45;        // px per ms that counts as a flick
const FRACTION = 0.35;     // of the sheet's size

const reduced = reducedMotion;  // P21 H1: Motion and effects (lib/effects.js)
const SKIP = "input[type=range], [data-no-swipe]";

export function useSwipeDismiss({ side = "bottom", onDismiss, enabled = true, shouldDismiss, onBlocked }) {
  const [node, setNode] = useState(null);
  const overlay = useRef(null);
  const setOverlay = useCallback((el) => { overlay.current = el; }, []);
  const dismiss = useRef(onDismiss);
  dismiss.current = onDismiss;
  const guard = useRef({});
  guard.current = { shouldDismiss, onBlocked };

  useEffect(() => {
    if (!node || !enabled) return undefined;
    const horizontal = side === "left" || side === "right";
    const sign = side === "bottom" || side === "right" ? 1 : -1;
    const size = () => (horizontal ? node.offsetWidth : node.offsetHeight) || 1;
    let g = null;        // the gesture in progress
    let busy = false;    // flying off, ignore new touches

    const scrolledAway = (el) => {
      for (let n = el; n && n !== node.parentNode; n = n.parentElement) {
        const cs = getComputedStyle(n);
        if (horizontal) {
          if (/(auto|scroll)/.test(cs.overflowX) && n.scrollWidth > n.clientWidth + 1) return true;
        } else if (/(auto|scroll)/.test(cs.overflowY) && n.scrollHeight > n.clientHeight + 1 && n.scrollTop > 0) return true;
        if (n === node) break;
      }
      return false;
    };

    const paint = (offset) => {
      const t = horizontal ? `translate3d(${sign * offset}px,0,0)` : `translate3d(0,${offset}px,0)`;
      node.style.transition = "none";
      node.style.transform = t;
      if (overlay.current) { overlay.current.style.transition = "none"; overlay.current.style.opacity = String(Math.max(0, 1 - offset / size())); }
    };

    const begin = (x, y, target, fromHandle) => {
      if (busy) return;
      if (!fromHandle && target.closest?.(SKIP)) return;
      if (!fromHandle && scrolledAway(target)) return;
      g = { x, y, t: performance.now(), engaged: false, dead: false, fromHandle, last: [{ t: performance.now(), o: 0 }], offset: 0 };
    };

    const move = (x, y, e) => {
      if (!g || g.dead) return;
      const dx = x - g.x, dy = y - g.y;
      const along = horizontal ? dx * sign : dy * sign;
      const across = horizontal ? dy : dx;
      if (!g.engaged) {
        if (Math.max(Math.abs(along), Math.abs(across)) < LOCK) return;
        if (Math.abs(across) > Math.abs(along) || along < 0) { g.dead = true; return; }
        g.engaged = true;
        g.x = x; g.y = y;   // measure from here so the sheet does not jump by the lock distance
        return;
      }
      if (e?.cancelable) e.preventDefault();
      const o = Math.max(0, (horizontal ? (x - g.x) * sign : (y - g.y) * sign));
      g.offset = o;
      const now = performance.now();
      g.last.push({ t: now, o });
      while (g.last.length > 2 && now - g.last[0].t > 90) g.last.shift();
      paint(o);
    };

    const end = () => {
      const cur = g;
      g = null;
      if (!cur || !cur.engaged) return;
      const a = cur.last[0], b = cur.last[cur.last.length - 1];
      const v = b.t > a.t ? (b.o - a.o) / (b.t - a.t) : 0;
      const s = size();
      const wants = cur.offset > s * FRACTION || (v > FLING && cur.offset > 12);
      const blocked = wants && guard.current.shouldDismiss && guard.current.shouldDismiss() === false;
      if (blocked) guard.current.onBlocked?.();
      if (wants && !blocked) {
        busy = true;
        const left = s - cur.offset;
        const ms = reduced() ? 1 : Math.round(Math.min(300, Math.max(150, v > 0.1 ? left / v : 260)));
        node.dataset.swiped = "true";
        node.style.transition = `transform ${ms}ms ${SPRING}`;
        node.style.transform = horizontal ? `translate3d(${sign * (s + 24)}px,0,0)` : `translate3d(0,${s + 24}px,0)`;
        if (overlay.current) { overlay.current.dataset.swiped = "true"; overlay.current.style.transition = `opacity ${ms}ms ease-out`; overlay.current.style.opacity = "0"; }
        window.setTimeout(() => dismiss.current?.(), ms);
        return;
      }
      const ms = reduced() ? 1 : 340;
      node.style.transition = `transform ${ms}ms ${SPRING}`;
      node.style.transform = "translate3d(0,0,0)";
      if (overlay.current) { overlay.current.style.transition = `opacity ${ms}ms ease-out`; overlay.current.style.opacity = ""; }
      window.setTimeout(() => { if (!busy) { node.style.transition = ""; node.style.transform = ""; if (overlay.current) overlay.current.style.transition = ""; } }, ms + 30);
    };

    const isHandle = (t) => !!t.closest?.("[data-sheet-handle]");
    const ts = (e) => { const p = e.touches[0]; if (p && e.touches.length === 1) begin(p.clientX, p.clientY, e.target, isHandle(e.target)); };
    const tm = (e) => { const p = e.touches[0]; if (p) move(p.clientX, p.clientY, e); };
    const te = () => end();
    node.addEventListener("touchstart", ts, { passive: true });
    node.addEventListener("touchmove", tm, { passive: false });
    node.addEventListener("touchend", te, { passive: true });
    node.addEventListener("touchcancel", te, { passive: true });

    // a mouse can drag the handle (desktop windows narrowed to a phone width, or a trackpad)
    const pd = (e) => {
      if (e.pointerType !== "mouse" || e.button !== 0 || !isHandle(e.target)) return;
      begin(e.clientX, e.clientY, e.target, true);
      const pm = (ev) => move(ev.clientX, ev.clientY, ev);
      const pu = () => { window.removeEventListener("pointermove", pm); window.removeEventListener("pointerup", pu); end(); };
      window.addEventListener("pointermove", pm);
      window.addEventListener("pointerup", pu);
    };
    node.addEventListener("pointerdown", pd);
    return () => {
      node.removeEventListener("touchstart", ts);
      node.removeEventListener("touchmove", tm);
      node.removeEventListener("touchend", te);
      node.removeEventListener("touchcancel", te);
      node.removeEventListener("pointerdown", pd);
    };
  }, [node, enabled, side]);

  return { setNode, setOverlay, handleProps: { "data-sheet-handle": "", style: { touchAction: "none" } } };
}

/** Compose several refs (a forwarded ref plus the hook's callback ref). */
export const mergeRefs = (...refs) => (el) => refs.forEach((r) => { if (typeof r === "function") r(el); else if (r) r.current = el; });
