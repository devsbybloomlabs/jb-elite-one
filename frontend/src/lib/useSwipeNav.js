/**
 * Swipe left or right on an area to go to the next or previous page of it (P21 D: the Command Deck slides).
 * Sheets and drawers use useSwipeDismiss; this one only reads the gesture, it never moves the element, so a vertical
 * scroll is never taken over. A swipe that starts inside something that scrolls sideways (a wide table, a tab row),
 * a form control or [data-no-swipe] is left alone.
 *
 *   const ref = useSwipeNav({ onNext: () => go(1), onPrev: () => go(-1) });
 *   <div ref={ref}>...</div>
 */
import { useCallback, useEffect, useRef, useState } from "react";

const DISTANCE = 56;   // px of travel that counts as a swipe
const FLING = 0.35;    // px per ms that counts as a flick, even when short
const MIN_FLICK = 28;  // a flick still has to travel this far, so a tap that slides a little is not a swipe
const SKIP = "input, textarea, select, [contenteditable=true], [data-no-swipe], [role=tablist]";

function scrollsSideways(el, stop) {
  for (let n = el; n && n !== stop; n = n.parentElement) {
    if (n.scrollWidth > n.clientWidth + 1) {
      const o = getComputedStyle(n).overflowX;
      if (o === "auto" || o === "scroll") return true;
    }
  }
  return false;
}

export default function useSwipeNav({ onNext, onPrev, enabled = true }) {
  const [node, setNode] = useState(null);
  const cb = useRef({ onNext, onPrev });
  cb.current = { onNext, onPrev };

  useEffect(() => {
    if (!node || !enabled) return undefined;
    let g = null;
    const start = (e) => {
      const t = e.touches[0];
      if (e.touches.length !== 1 || e.target.closest?.(SKIP) || scrollsSideways(e.target, node)) { g = null; return; }
      g = { x: t.clientX, y: t.clientY, at: performance.now(), axis: null };
    };
    const move = (e) => {
      if (!g || g.axis) return;
      const t = e.touches[0];
      const dx = Math.abs(t.clientX - g.x), dy = Math.abs(t.clientY - g.y);
      if (dx > 10 || dy > 10) g.axis = dx > dy * 1.4 ? "x" : "y";
    };
    const end = (e) => {
      if (!g || g.axis !== "x") { g = null; return; }
      const t = e.changedTouches[0];
      const dx = t.clientX - g.x;
      const speed = Math.abs(dx) / Math.max(1, performance.now() - g.at);
      g = null;
      if (Math.abs(dx) < MIN_FLICK || (Math.abs(dx) < DISTANCE && speed < FLING)) return;
      if (dx < 0) cb.current.onNext?.(); else cb.current.onPrev?.();
    };
    const cancel = () => { g = null; };
    const on = [["touchstart", start], ["touchmove", move], ["touchend", end], ["touchcancel", cancel]];
    on.forEach(([k, fn]) => node.addEventListener(k, fn, { passive: true }));
    return () => on.forEach(([k, fn]) => node.removeEventListener(k, fn));
  }, [node, enabled]);

  return useCallback((el) => setNode(el), []);
}
