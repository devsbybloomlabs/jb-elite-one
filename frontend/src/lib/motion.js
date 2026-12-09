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

/**
 * P21 H2: the one spring for everything that slides or pops over the page: Dialog, Sheet (drawers, Me, menus),
 * AdaptiveSheet (the phone's bottom sheets) and the swipe-to-dismiss release (lib/useSwipeDismiss.js). An iOS-like
 * critically damped curve: quick out of the gate, long soft settle, no overshoot, so it reads as a spring without the
 * cost of a physics loop. Open takes 420 ms, close 200 ms (closing should never make you wait).
 * `SPRING_CLASS` carries it for the Radix `data-state` animations (tailwindcss-animate); at Motion and effects Light
 * (`motion-reduce:` follows the setting) it is a 120 ms fade with no travel and no scale; Off stops it altogether.
 * Sheets add `SPRING_SHEET` (they travel from an edge to rest at no transform); Dialog adds `SPRING_DIALOG` (it rests at
 * its centring translate, so "no travel" means starting there).
 */
export const SPRING = { curve: "cubic-bezier(0.32, 0.72, 0, 1)", open: 420, close: 200 };
export const SPRING_CLASS = "[animation-timing-function:cubic-bezier(0.32,0.72,0,1)] data-[state=open]:[animation-duration:420ms] "
  + "data-[state=closed]:[animation-duration:200ms] motion-reduce:data-[state=open]:[animation-duration:120ms] "
  + "motion-reduce:data-[state=closed]:[animation-duration:120ms] motion-reduce:[--tw-enter-scale:1] motion-reduce:[--tw-exit-scale:1]";
export const SPRING_SHEET = `${SPRING_CLASS} motion-reduce:[--tw-enter-translate-x:0] motion-reduce:[--tw-enter-translate-y:0] `
  + "motion-reduce:[--tw-exit-translate-x:0] motion-reduce:[--tw-exit-translate-y:0]";
export const SPRING_DIALOG = `${SPRING_CLASS} motion-reduce:[--tw-enter-translate-y:-50%] motion-reduce:[--tw-exit-translate-y:-50%]`;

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

// Fade + small rise for a whole route's content when the section changes. Since P21 H2 the router runs a view transition
// with an exit (lib/routeTransition.jsx) where the browser has View Transitions; this enter is the fallback elsewhere.
export function useRouteEnter(key) {
  const ref = useRef(null);
  const prevKey = useRef(key);
  useEffect(() => {
    if (prevKey.current === key) return undefined; // mount (incl. StrictMode's second run): content is already in place
    prevKey.current = key;
    const el = ref.current;
    if (!el || document.documentElement.hasAttribute("data-route-transition")) return undefined;
    const tween = gsap.fromTo(el, { autoAlpha: 0, y: travel(8) }, { autoAlpha: 1, y: 0, duration: dur(0.22), ease: EASE_OUT, clearProps: "opacity,visibility,transform" });
    return () => { tween.kill(); gsap.set(el, { clearProps: "opacity,visibility,transform" }); };
  }, [key]);
  return ref;
}

export { gsap };
