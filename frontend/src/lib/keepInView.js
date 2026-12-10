/**
 * Bars never cover the field you are typing in, or a control reached by keyboard (P21 H2: PLAT-10, SALES-21). The browser scrolls a focused field into
 * the visual viewport, but it does not know about our own bars: the phone top bar, the floating tab bar, and the sticky
 * footers pages pin to the bottom (the quotation total, a role editor's Save row). After a field gets focus, and again
 * when the on-screen keyboard changes the visual viewport, this measures what is left between those bars and scrolls the
 * page just enough that the field sits inside it.
 *
 * Mark a page's own sticky footer with `data-sticky-bottom` (and a sticky header with `data-sticky-top`). Fields inside
 * dialogs and sheets are left alone: AdaptiveSheet and Search lift themselves above the keyboard.
 * Installed once by AppShell (`useKeepFieldsInView()`).
 */
import { useEffect } from "react";
import { motionOff, reducedMotion } from "@/lib/effects";

const FIELD = /^(INPUT|TEXTAREA|SELECT)$/;
const GAP = 12;
const TOP_BARS = '[data-testid="phone-topbar"], [data-sticky-top]';
const BOTTOM_BARS = '[data-testid="bottom-bar"]:not([data-hidden="true"]) > *, [data-sticky-bottom]';

const typingIn = (el) => !!el && (FIELD.test(el.tagName) || el.isContentEditable) && el.type !== "checkbox" && el.type !== "radio";
// a button or link reached by keyboard (Tab, or a phone's keyboard Next) is kept clear of the bars too; a tap leaves it
// where the finger found it
const keyboardFocus = (el) => { try { return !!el?.matches?.(":focus-visible"); } catch { return false; } };
const watched = (el) => typingIn(el) || keyboardFocus(el);

/** The band of the visual viewport no bar covers, in the same coordinates as getBoundingClientRect. */
export function clearBand(doc = document, win = window) {
  const vv = win.visualViewport;
  const viewTop = vv ? vv.offsetTop : 0;
  const viewBottom = vv ? vv.offsetTop + vv.height : win.innerHeight;
  const mid = (viewTop + viewBottom) / 2;
  let top = viewTop;
  let bottom = viewBottom;
  const shown = (el) => {
    const r = el.getBoundingClientRect();
    if (!r.height || !r.width) return null;
    const cs = win.getComputedStyle(el);
    return cs.visibility === "hidden" || cs.display === "none" ? null : r;
  };
  doc.querySelectorAll(TOP_BARS).forEach((el) => {
    const r = shown(el);
    if (r && r.top <= mid && r.bottom > top) top = Math.min(r.bottom, mid);
  });
  doc.querySelectorAll(BOTTOM_BARS).forEach((el) => {
    const r = shown(el);
    if (r && r.bottom >= mid && r.top < bottom) bottom = Math.max(r.top, mid);
  });
  return { top, bottom };
}

/** Scroll the page so `el` sits inside the clear band. Returns the distance scrolled (0 when it already fits). */
export function keepInView(el, doc = document, win = window) {
  if (!el?.getBoundingClientRect || el.closest?.('[role="dialog"], [role="alertdialog"], [data-keep-in-view="off"]')) return 0;
  const { top, bottom } = clearBand(doc, win);
  const r = el.getBoundingClientRect();
  let dy = 0;
  if (r.bottom > bottom - GAP) dy = Math.min(r.bottom - (bottom - GAP), r.top - (top + GAP));  // never push its top under the top bar
  else if (r.top < top + GAP) dy = r.top - (top + GAP);
  if (Math.abs(dy) < 1) return 0;
  win.scrollBy({ top: dy, behavior: motionOff() || reducedMotion() ? "auto" : "smooth" });
  return dy;
}

export function useKeepFieldsInView() {
  useEffect(() => {
    const timers = [];
    const later = () => {
      timers.splice(0).forEach(clearTimeout);
      // once at once-ish, and again after the keyboard and the tab bar have finished moving
      [60, 450].forEach((ms) => timers.push(setTimeout(() => { const el = document.activeElement; if (watched(el)) keepInView(el); }, ms)));
    };
    const onFocus = (e) => { if (watched(e.target)) later(); };
    const vv = window.visualViewport;
    document.addEventListener("focusin", onFocus);
    vv?.addEventListener("resize", later);
    return () => {
      timers.forEach(clearTimeout);
      document.removeEventListener("focusin", onFocus);
      vv?.removeEventListener("resize", later);
    };
  }, []);
}
