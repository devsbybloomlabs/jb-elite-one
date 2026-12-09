/**
 * Pull to refresh on phones (P18A). One gesture handler for the whole app, so two lists on a page never fight.
 *
 *   usePullToRefresh(() => reload());                    // a page that knows what to refresh
 *   usePullToRefresh(reloadEverything, { priority: 0 }); // a fallback (DataTable); a page's own handler wins
 *
 * Feel (the same spring as the sheets in useSwipeDismiss): the page follows the finger with resistance, a ring fills as
 * you pull, a light tick marks the point where letting go will refresh, then the page rests below a spinner until the
 * work is done and springs back. It only starts at the very top of the page (scrollY 0), only for a mostly vertical drag
 * with one finger, never inside a dialog or sheet, never from a sideways scroller or a scrolled inner list, and it does
 * nothing at all from the desktop layout (lg and up). With reduced motion the page stays put and only the ring shows.
 */
import { useEffect, useRef } from "react";
import { haptic } from "@/lib/haptics";
import { reducedMotion } from "@/lib/effects";

const SPRING = "cubic-bezier(0.32, 0.72, 0, 1)";
const LOCK = 8;          // px before we decide which way a drag goes
const THRESHOLD = 64;    // shown pull (after resistance) that arms a refresh
const HOLD = 56;         // where the page rests while it refreshes
const MAX = 86;
const MIN_SPIN_MS = 600; // a refresh never flashes by
const PHONE = "(max-width: 1023.98px)";
const BLOCK = "[role=dialog], [role=alertdialog], [role=listbox], [role=menu], [data-radix-popper-content-wrapper], [data-no-ptr], [data-sheet-handle], input[type=range], .leaflet-container, textarea";

const stack = [];
let seq = 0;
let installed = false;
let ring = null;
let busy = false;

const reduced = reducedMotion;  // P21 H1: Motion and effects (lib/effects.js)
const best = () => stack.reduce((b, h) => (!b || h.priority >= b.priority ? h : b), null);

/** Resistance: one half of the finger's travel until the arming point, then it gets heavy. */
const rubber = (dy) => (dy <= THRESHOLD * 2 ? dy * 0.5 : Math.min(MAX, THRESHOLD + (dy - THRESHOLD * 2) * 0.18));

function makeRing() {
  const el = document.createElement("div");
  el.setAttribute("aria-hidden", "true");
  el.style.cssText = "position:fixed;left:50%;top:0;z-index:35;width:34px;height:34px;margin-left:-17px;border-radius:50%;display:grid;place-items:center;pointer-events:none;opacity:0;"
    + "background:rgb(var(--ink-700));color:rgb(var(--fg));box-shadow:0 2px 10px rgba(0,0,0,0.18);will-change:transform,opacity;";
  el.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" style="transform-origin:center"><circle cx="12" cy="12" r="9" stroke-dasharray="56.5" stroke-dashoffset="56.5"/></svg>';
  document.body.appendChild(el);
  return el;
}

const page = () => document.querySelector("main");

function paint(offset, progress, spinning = false) {
  ring ||= makeRing();
  const safe = "env(safe-area-inset-top, 0px)";
  ring.style.transition = "none";
  ring.style.opacity = String(Math.min(1, progress * 1.4));
  ring.style.top = `calc(${safe} + ${Math.max(6, offset / 2 - 17)}px)`;
  ring.style.transform = `scale(${0.6 + 0.4 * Math.min(1, progress)})`;
  const svg = ring.firstChild;
  const c = svg.firstChild;
  if (spinning) {
    c.style.strokeDashoffset = "14";
    svg.style.animation = "ptr-spin 0.8s linear infinite";
    svg.style.transform = "";
  } else {
    svg.style.animation = "none";
    c.style.strokeDashoffset = String(56.5 * (1 - Math.min(1, progress)));
    svg.style.transform = `rotate(${progress * 270}deg)`;
  }
  const el = page();
  if (el && !reduced()) { el.style.transition = "none"; el.style.transform = `translate3d(0,${offset}px,0)`; }
}

function settle(ms = 340) {
  const el = page();
  if (el && !reduced()) {
    el.style.transition = `transform ${ms}ms ${SPRING}`;
    el.style.transform = "translate3d(0,0,0)";
    window.setTimeout(() => { el.style.transition = ""; el.style.transform = ""; }, ms + 30);  // clear it: no stray containing block
  }
  if (ring) {
    ring.style.transition = `opacity ${Math.round(ms * 0.7)}ms ease-out, top ${ms}ms ${SPRING}`;
    ring.style.opacity = "0";
  }
}

/** True when the finger started somewhere this gesture must leave alone. */
function blocked(target) {
  if (document.body.hasAttribute("data-scroll-locked") || document.body.style.overflow === "hidden") return true;  // a modal sheet is open
  if (!(target instanceof Element)) return true;
  if (target.closest(BLOCK)) return true;
  for (let n = target; n && n !== document.body; n = n.parentElement) {
    const cs = getComputedStyle(n);
    if (/(auto|scroll)/.test(cs.overflowY) && n.scrollHeight > n.clientHeight + 1 && n.scrollTop > 0) return true;   // a list scrolled down inside the page
    if (/(auto|scroll)/.test(cs.overflowX) && n.scrollWidth > n.clientWidth + 1) return true;                         // a sideways scroller
  }
  return false;
}

function install() {
  let g = null;
  const start = (e) => {
    if (busy || !stack.length || e.touches.length !== 1 || !window.matchMedia(PHONE).matches) return;
    if (window.scrollY > 1 || blocked(e.target)) return;
    g = { x: e.touches[0].clientX, y: e.touches[0].clientY, engaged: false, dead: false, offset: 0, armed: false };
  };
  const move = (e) => {
    if (!g || g.dead) return;
    const t = e.touches[0];
    const dy = t.clientY - g.y, dx = t.clientX - g.x;
    if (!g.engaged) {
      if (Math.max(Math.abs(dy), Math.abs(dx)) < LOCK) return;
      if (dy <= 0 || Math.abs(dx) > Math.abs(dy) || window.scrollY > 1) { g.dead = true; return; }
      g.engaged = true;
      g.y = t.clientY;  // measure from here so the page does not jump by the lock distance
      return;
    }
    if (e.cancelable) e.preventDefault();
    const o = Math.max(0, rubber(t.clientY - g.y));
    g.offset = o;
    const armed = o >= THRESHOLD;
    if (armed !== g.armed) { g.armed = armed; haptic("tick"); }
    paint(o, o / THRESHOLD);
  };
  const end = async () => {
    const cur = g;
    g = null;
    if (!cur || !cur.engaged) return;
    const h = best();
    if (!cur.armed || !h) { settle(); return; }
    busy = true;
    paint(HOLD, 1, true);
    const el = page();
    if (el && !reduced()) { el.style.transition = `transform 260ms ${SPRING}`; el.style.transform = `translate3d(0,${HOLD}px,0)`; }
    haptic("light");
    const t0 = performance.now();
    try { await h.fn(); } catch { /* the page shows its own error */ }
    const wait = Math.max(0, MIN_SPIN_MS - (performance.now() - t0));
    window.setTimeout(() => { busy = false; settle(380); }, wait);
  };
  document.addEventListener("touchstart", start, { passive: true });
  document.addEventListener("touchmove", move, { passive: false });
  document.addEventListener("touchend", end, { passive: true });
  document.addEventListener("touchcancel", end, { passive: true });
}

/** Register `fn` (may return a promise) as what pulling down refreshes, while the component is mounted. */
export function usePullToRefresh(fn, { priority = 1, enabled = true } = {}) {
  const latest = useRef(fn);
  latest.current = fn;
  useEffect(() => {
    if (!enabled) return undefined;
    const h = { id: ++seq, priority, fn: () => latest.current() };
    stack.push(h);
    if (!installed) { installed = true; install(); }
    document.documentElement.style.overscrollBehaviorY = "contain";  // no browser pull-to-refresh or bounce on top of ours
    return () => {
      stack.splice(stack.indexOf(h), 1);
      if (!stack.length) document.documentElement.style.overscrollBehaviorY = "";
    };
  }, [priority, enabled]);
}
