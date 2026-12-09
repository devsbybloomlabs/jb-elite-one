/**
 * One page scroll lock for every modal, sheet, drawer, side panel and full-screen overlay.
 *
 * Call `useScrollLock(open)` in the overlay. Locks are ref-counted, so a dialog opened from a sheet keeps the page frozen
 * until the last one closes, and the page then returns to the exact scroll position it had.
 *
 * Hard lock (default): the body becomes `position: fixed` at `top: -scrollY` (the only thing iOS Safari and the installed
 * PWA honour; `overflow: hidden` alone lets the page scroll). On a computer the scrollbar's width is kept as padding so
 * nothing shifts. The CSS lives in index.css under `body[data-jb-lock]` and uses !important to win over react-remove-scroll
 * (Radix Dialog), which also writes to the body, and whose own `data-scroll-locked` attribute we keep in place while any
 * lock is held (pull-to-refresh and the bars read it).
 *
 * Soft lock (`{ soft: true }`): for the guided tour, which has to scroll the page itself to reach each target. The page
 * is not frozen; the person's own wheel, touch and keys are blocked instead.
 *
 * While any lock is held a touch guard stops a finger from moving the page: a touch that starts outside a scroll
 * container is cancelled, and one inside a container is cancelled when it is already at that end (no scroll chaining).
 */
import { useEffect } from "react";

const ATTR = "data-jb-lock";
const RADIX_ATTR = "data-scroll-locked";

const holders = new Set();   // one entry per active lock: { soft }
let saved = null;            // { y } while the body is frozen
let observer = null;

const hardCount = () => [...holders].filter((h) => !h.soft).length;

function scroller(el, vertical, dir) {
  for (let n = el; n && n !== document.body && n !== document.documentElement; n = n.parentElement) {
    if (!(n instanceof Element)) continue;
    const cs = getComputedStyle(n);
    const ov = vertical ? cs.overflowY : cs.overflowX;
    if (!/(auto|scroll)/.test(ov)) continue;
    const size = vertical ? n.scrollHeight - n.clientHeight : n.scrollWidth - n.clientWidth;
    if (size <= 1) continue;
    const pos = vertical ? n.scrollTop : n.scrollLeft;
    // dir > 0: content moves down/right under the finger (scrolling up/left); the container must have room that way
    if (dir > 0 ? pos > 0 : pos < size - 1) return n;
    // at its end: it swallows the gesture rather than passing it on, so stop here
    return null;
  }
  return null;
}

let startX = 0;
let startY = 0;
const onTouchStart = (e) => { const t = e.touches[0]; if (t) { startX = t.clientX; startY = t.clientY; } };
const onTouchMove = (e) => {
  if (e.touches.length !== 1 || !e.cancelable) return;   // pinch zoom stays
  if (e.target instanceof Element && e.target.closest("input[type=range]")) return;
  const t = e.touches[0];
  const dy = t.clientY - startY;
  const dx = t.clientX - startX;
  const vertical = Math.abs(dy) >= Math.abs(dx);
  if (!scroller(e.target, vertical, vertical ? dy : dx)) {
    // a horizontal swipe on something that scrolls sideways is left alone by the check above; anything else is held
    e.preventDefault();
  }
};
const onWheel = (e) => {
  if (!e.cancelable || e.ctrlKey) return;   // ctrl+wheel is browser zoom
  const vertical = Math.abs(e.deltaY) >= Math.abs(e.deltaX);
  const d = vertical ? e.deltaY : e.deltaX;
  if (!d) return;
  if (!scroller(e.target, vertical, -d)) e.preventDefault();
};
const KEYS = new Set([" ", "PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown"]);
const onKey = (e) => {
  if (!KEYS.has(e.key) || e.defaultPrevented) return;
  const t = e.target;
  if (t instanceof Element && t.closest("input,textarea,select,button,a,[contenteditable],[role=option],[role=menuitem],[role=tab],[role=slider]")) return;
  if (document.body.hasAttribute(ATTR) && document.body.getAttribute(ATTR) === "soft") e.preventDefault();
};

function assertAttr() {
  const body = document.body;
  if (!holders.size) return;
  if (!body.hasAttribute(RADIX_ATTR)) body.setAttribute(RADIX_ATTR, "jb");   // react-remove-scroll clears it when its own dialog closes
}

function engage() {
  const body = document.body;
  const root = document.documentElement;
  const hard = hardCount() > 0;
  if (hard && !saved) {
    const y = window.scrollY || root.scrollTop || 0;
    const pad = Math.max(0, window.innerWidth - root.clientWidth);   // measured before the scrollbar goes
    saved = { y, behavior: root.style.scrollBehavior };
    body.style.setProperty("--jb-lock-top", `${-y}px`);
    body.style.setProperty("--jb-lock-pad", `${pad}px`);
  }
  body.setAttribute(ATTR, hard ? "hard" : "soft");
  body.setAttribute(RADIX_ATTR, "jb");
}

function release() {
  const body = document.body;
  const root = document.documentElement;
  if (holders.size) { engage(); return; }
  body.removeAttribute(ATTR);
  body.removeAttribute(RADIX_ATTR);
  if (saved) {
    const { y, behavior } = saved;
    saved = null;
    body.style.removeProperty("--jb-lock-top");
    body.style.removeProperty("--jb-lock-pad");
    root.style.scrollBehavior = "auto";   // no smooth scroll back
    window.scrollTo(0, y);
    root.style.scrollBehavior = behavior;
  }
}

function listen(on) {
  const m = on ? "addEventListener" : "removeEventListener";
  document[m]("touchstart", onTouchStart, { passive: true, capture: true });
  document[m]("touchmove", onTouchMove, { passive: false, capture: true });
  document[m]("wheel", onWheel, { passive: false, capture: true });
  document[m]("keydown", onKey, true);
  if (on) {
    observer = new MutationObserver(assertAttr);
    observer.observe(document.body, { attributes: true, attributeFilter: [RADIX_ATTR] });
  } else if (observer) { observer.disconnect(); observer = null; }
}

/** Lock the page while `active` is true. `soft` leaves programmatic scrolling alone (the tour). */
export function lockScroll({ soft = false } = {}) {
  const h = { soft };
  if (!holders.size) listen(true);
  holders.add(h);
  engage();
  let done = false;
  return () => {
    if (done) return;
    done = true;
    holders.delete(h);
    if (!holders.size) listen(false);
    release();
  };
}

export function useScrollLock(active = true, opts) {
  const soft = !!opts?.soft;
  useEffect(() => (active ? lockScroll({ soft }) : undefined), [active, soft]);
}

export const isScrollLocked = () => holders.size > 0;

/** Drop-in for overlays built from Radix parts: render it inside the portal (it mounts only while the overlay is open). */
export function ScrollLock({ soft = false }) {
  useScrollLock(true, { soft });
  return null;
}
