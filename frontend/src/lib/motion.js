import { useEffect, useLayoutEffect, useRef } from "react";
import gsap from "gsap";
import { motionOff, reducedMotion } from "@/lib/effects";

// Shared motion vocabulary. Snappy: UI moves stay under ~320ms, ease-out for entrances.
export const EASE_OUT = "power3.out";
export const EASE_IN_OUT = "power2.inOut";
// Recharts redraws the whole chart on every resize frame. While the sidebar tween runs (0.36s) hold charts at their old size
// and redraw once just after it ends. Pair with overflow-x-clip on the wrapper so the stale chart cannot spill sideways.
export const CHART_RESIZE_MS = 400;
export const DUR = { fast: 0.16, base: 0.24, panel: 0.32 };

// P21 H1: one reader for how much may move (lib/effects.js): true at Motion and effects Light and Off, and on Auto
// when the OS asks for reduced motion. Kept under its old name for the components that import it from here.
export const prefersReducedMotion = reducedMotion;

// Reduced motion keeps the change but drops the travel: a short fade, no movement. Off drops the fade too.
export const travel = (px) => (prefersReducedMotion() ? 0 : px);
export const dur = (seconds) => (motionOff() ? 0 : prefersReducedMotion() ? Math.min(seconds, 0.12) : seconds);

// Stagger children marked data-rise inside a container. Runs once on mount.
// Elements are cleared back to their natural style afterwards, so nothing stays hidden or transformed.
export function useRiseIn({ selector = "[data-rise]", stagger = 0.05, y = 12, duration = DUR.base, deps = [] } = {}) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return undefined;
    const items = root.querySelectorAll(selector);
    if (!items.length) return undefined;
    const tween = gsap.fromTo(
      items,
      { autoAlpha: 0, y: travel(y) },
      { autoAlpha: 1, y: 0, duration: dur(duration), ease: EASE_OUT, stagger: prefersReducedMotion() ? 0 : stagger, clearProps: "opacity,visibility,transform" },
    );
    return () => tween.kill();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return ref;
}

// One element rising in on mount, offset by its index so a row of cards staggers.
export function useRiseSelf(index = 0) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const tween = gsap.fromTo(el, { autoAlpha: 0, y: travel(12) },
      { autoAlpha: 1, y: 0, duration: dur(DUR.base), ease: EASE_OUT, delay: prefersReducedMotion() ? 0 : index * 0.05, clearProps: "opacity,visibility,transform" });
    return () => { tween.kill(); gsap.set(el, { clearProps: "opacity,visibility,transform" }); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return ref;
}

// Fade + small rise for a whole route's content when the section changes. No exit animation, so navigation stays instant.
export function useRouteEnter(key) {
  const ref = useRef(null);
  const prevKey = useRef(key);
  useEffect(() => {
    if (prevKey.current === key) return undefined; // mount (incl. StrictMode's second run): content is already in place
    prevKey.current = key;
    const el = ref.current;
    if (!el) return undefined;
    const tween = gsap.fromTo(el, { autoAlpha: 0, y: travel(8) }, { autoAlpha: 1, y: 0, duration: dur(0.22), ease: EASE_OUT, clearProps: "opacity,visibility,transform" });
    return () => { tween.kill(); gsap.set(el, { clearProps: "opacity,visibility,transform" }); };
  }, [key]);
  return ref;
}

export { gsap };
