/**
 * Gradual Blur (after React Bits'), done the cheap way: a scrolling box fades out at the edge that still has more
 * under it (top, bottom or both), and not at all when everything fits. A mask on the box itself (data-vfade, CSS in
 * index.css), so no extra layers, no blur filter and no cost while scrolling beyond a class flip.
 *
 *   const fade = useEdgeFade();
 *   <div ref={fade} className="overflow-y-auto">...</div>
 *
 * Used on the phone bottom sheet's scroll area (AdaptiveSheet). Reduced motion: same (it is not motion).
 */
import { useCallback, useRef } from "react";

export default function useEdgeFade() {
  const cleanup = useRef(null);
  return useCallback((el) => {
    cleanup.current?.();
    cleanup.current = null;
    if (!el) return;
    const sync = () => {
      const can = el.scrollHeight > el.clientHeight + 2;
      const t = can && el.scrollTop > 2;
      const b = can && el.scrollTop + el.clientHeight < el.scrollHeight - 2;
      const v = t && b ? "both" : t ? "top" : b ? "bottom" : "";
      if (v) el.dataset.vfade = v; else delete el.dataset.vfade;
    };
    sync();
    el.addEventListener("scroll", sync, { passive: true });
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(sync) : null;
    ro?.observe(el);
    if (el.firstElementChild) ro?.observe(el.firstElementChild);
    const mo = new MutationObserver(sync);
    mo.observe(el, { childList: true, subtree: true });
    cleanup.current = () => { el.removeEventListener("scroll", sync); ro?.disconnect(); mo.disconnect(); };
  }, []);
}
