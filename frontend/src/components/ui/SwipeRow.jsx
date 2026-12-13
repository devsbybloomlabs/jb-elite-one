/**
 * A list row you can swipe on a phone (P18A): right reveals one action, left reveals another, a long swipe commits.
 * Built for approvals (green Approve on the right swipe, red Reject on the left), but it knows nothing about them.
 *
 *   <SwipeRow right={{ label: "Approve", Icon: Check, color: SWIPE_COLORS.approve, onCommit }}
 *             left={{ label: "Reject", Icon: X, color: SWIPE_COLORS.reject, onCommit, collapse: false }}
 *             hint={first} className="..." innerClassName="px-4 py-3.5">...</SwipeRow>
 *
 * Feel (the same spring as the sheets in useSwipeDismiss): the row follows the finger one to one up to the commit point,
 * then gets heavy (rubber band); crossing the commit point gives a light tick and the icon pops; letting go past it, or
 * with a quick flick, commits; letting go before it springs back. A commit with `collapse` (the default) flies the row out
 * and closes the gap, then calls `onCommit`; with `collapse: false` the row springs back first (use it when a sheet must
 * ask something, like a reason). Vertical drags are never touched, so the list still scrolls; the first sideways move
 * decides (axis lock). A one-time hint nudges the first row both ways. The row's own tap and keyboard handlers still work,
 * and the desktop layout never renders this.
 */
import { useEffect, useRef } from "react";
import { haptic } from "@/lib/haptics";
import { reducedMotion } from "@/lib/effects";

const SPRING = "cubic-bezier(0.32, 0.72, 0, 1)";
const LOCK = 8;       // px before we decide which way a gesture goes
const FLING = 0.55;   // px per ms that counts as a flick
const HINT_KEY = "jb_swipe_hint";

const reduced = reducedMotion;  // P21 H1: Motion and effects (lib/effects.js)
const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - ((-2 * t + 2) ** 2) / 2);

/** The two swipe colours (Approve green, Reject red): approvals pages pass these, never their own hex. */
export const SWIPE_COLORS = { approve: "#16a34a", reject: "#dc2626" };

export default function SwipeRow({ as: Tag = "li", right, left, enabled = true, hint = false, className = "", innerClassName = "", children, ...rest }) {
  const root = useRef(null);
  const fg = useRef(null);
  const bgR = useRef(null);
  const bgL = useRef(null);
  const props = useRef({});
  props.current = { right, left };

  useEffect(() => {
    const el = root.current;
    const front = fg.current;
    if (!el || !front || !enabled) return undefined;
    let g = null;
    let busy = false;
    let alive = true;
    let hintRaf = 0;
    const timers = [];
    const later = (fn, ms) => { const t = window.setTimeout(() => { if (alive) fn(); }, ms); timers.push(t); };

    const commitAt = () => Math.min(el.offsetWidth * 0.45, 160);
    const paint = (x, armed = false) => {
      front.style.transform = `translate3d(${x}px,0,0)`;
      const r = bgR.current, l = bgL.current;
      if (r) { r.style.opacity = x > 0 ? String(Math.min(1, x / 36)) : "0"; r.dataset.armed = String(armed && x > 0); }
      if (l) { l.style.opacity = x < 0 ? String(Math.min(1, -x / 36)) : "0"; l.dataset.armed = String(armed && x < 0); }
    };
    const rubber = (dx) => {
      const a = Math.abs(dx), c = commitAt();
      const shown = a <= c ? a : Math.min(el.offsetWidth * 0.6, c + (a - c) * 0.25);
      return Math.sign(dx) * shown;
    };
    const opaque = () => {  // the front must hide the colours behind it: take the card's own background, light or dark
      const host = el.closest(".card") || el.parentElement;
      const bg = host ? getComputedStyle(host).backgroundColor : "";
      front.style.backgroundColor = !bg || /rgba\(.*,\s*0\)$/.test(bg) || bg === "transparent" ? "rgb(var(--ink-800))" : bg;
    };
    const spring = (ms = 340) => {
      front.style.transition = `transform ${ms}ms ${SPRING}`;
      front.style.transform = "translate3d(0,0,0)";
      [bgR.current, bgL.current].forEach((b) => { if (b) { b.style.transition = `opacity ${ms}ms ease-out`; b.style.opacity = "0"; b.dataset.armed = "false"; } });
      later(() => { front.style.transition = ""; front.style.transform = ""; front.style.backgroundColor = ""; [bgR.current, bgL.current].forEach((b) => { if (b) b.style.transition = ""; }); }, ms + 30);
    };
    const stopHint = () => { if (hintRaf) { cancelAnimationFrame(hintRaf); hintRaf = 0; paint(0); front.style.backgroundColor = ""; } };

    const start = (e) => {
      if (busy || e.touches.length !== 1 || e.target.closest?.("[data-no-swipe], input, textarea, select")) return;
      stopHint();
      const t = e.touches[0];
      g = { x: t.clientX, y: t.clientY, engaged: false, dead: false, armed: false, dx: 0, pts: [{ t: performance.now(), x: 0 }] };
    };
    const move = (e) => {
      if (!g || g.dead) return;
      const t = e.touches[0];
      const dx = t.clientX - g.x, dy = t.clientY - g.y;
      if (!g.engaged) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) < LOCK) return;
        const dir = Math.sign(dx);
        const a = dir > 0 ? props.current.right : props.current.left;
        if (Math.abs(dy) > Math.abs(dx) * 0.8 || !a) { g.dead = true; return; }  // a scroll, or nothing to do that way
        g.engaged = true;
        g.x = t.clientX;  // measure from here so the row does not jump by the lock distance
        opaque();
        front.style.transition = "none";
        return;
      }
      if (e.cancelable) e.preventDefault();
      const raw = t.clientX - g.x;
      const dir = Math.sign(raw) || 0;
      const a = dir > 0 ? props.current.right : dir < 0 ? props.current.left : null;
      const x = a ? rubber(raw) : 0;
      g.dx = x;
      const now = performance.now();
      g.pts.push({ t: now, x });
      while (g.pts.length > 2 && now - g.pts[0].t > 90) g.pts.shift();
      const armed = Math.abs(x) >= commitAt();
      if (armed !== g.armed) { g.armed = armed; haptic("tick"); }
      paint(x, armed);
    };
    const finish = (dir, action) => {
      busy = true;
      const w = el.offsetWidth;
      if (action.collapse === false) {  // a sheet has to ask something first: settle, then ask
        spring(300);
        later(() => { busy = false; action.onCommit?.(); }, 220);
        return;
      }
      front.style.transition = `transform 240ms ${SPRING}`;
      front.style.transform = `translate3d(${dir * (w + 16)}px,0,0)`;
      later(() => {
        const h = el.offsetHeight;
        el.style.height = `${h}px`;
        el.style.overflow = "hidden";
        // eslint-disable-next-line no-unused-expressions
        el.offsetHeight;  // flush, so the height change animates
        el.style.transition = `height 220ms ${SPRING}, opacity 220ms ease-out`;
        el.style.height = "0px";
        el.style.opacity = "0";
        later(() => {
          action.onCommit?.();
          // if the list kept this row (the caller refused), bring it back instead of leaving a hole
          later(() => { busy = false; el.style.transition = ""; el.style.height = ""; el.style.opacity = ""; front.style.transition = ""; front.style.transform = ""; front.style.backgroundColor = ""; paint(0); }, 1200);
        }, 230);
      }, 200);
    };
    const end = () => {
      const cur = g;
      g = null;
      if (!cur || !cur.engaged) return;
      const a = cur.pts[0], b = cur.pts[cur.pts.length - 1];
      const v = b.t > a.t ? (b.x - a.x) / (b.t - a.t) : 0;
      const dir = Math.sign(cur.dx);
      const action = dir > 0 ? props.current.right : dir < 0 ? props.current.left : null;
      const flick = Math.abs(v) > FLING && Math.sign(v) === dir && Math.abs(cur.dx) > 48;
      if (action && (Math.abs(cur.dx) >= commitAt() || flick)) {
        if (!cur.armed) haptic("tick");
        finish(dir, action);
      } else spring(reduced() ? 1 : 340);
    };

    el.addEventListener("touchstart", start, { passive: true });
    el.addEventListener("touchmove", move, { passive: false });
    el.addEventListener("touchend", end, { passive: true });
    el.addEventListener("touchcancel", end, { passive: true });

    // the one-time hint: a small nudge right, then left, the first time a phone shows a swipe row
    let io = null;
    if (hint && !reduced() && typeof IntersectionObserver !== "undefined") {
      let seen = false;
      try { seen = !!localStorage.getItem(HINT_KEY); } catch { seen = true; }
      if (!seen) {
        io = new IntersectionObserver(([entry]) => {
          if (!entry.isIntersecting) return;
          io.disconnect();
          later(() => {
            if (g || busy) return;
            try { localStorage.setItem(HINT_KEY, "1"); } catch { /* private mode */ }
            opaque();
            front.style.transition = "none";
            const t0 = performance.now(), D = 1700, N = 52;
            const frame = (t) => {
              const p = Math.min(1, (t - t0) / D);
              const q = p < 0.25 ? ease(p / 0.25) : p < 0.5 ? 1 - ease((p - 0.25) / 0.25) : p < 0.75 ? -ease((p - 0.5) / 0.25) : -(1 - ease((p - 0.75) / 0.25));
              paint(q * N);
              if (p < 1) hintRaf = requestAnimationFrame(frame);
              else { hintRaf = 0; paint(0); front.style.backgroundColor = ""; front.style.transition = ""; front.style.transform = ""; }
            };
            hintRaf = requestAnimationFrame(frame);
          }, 900);
        }, { threshold: 0.9 });
        io.observe(el);
      }
    }

    return () => {
      alive = false;
      timers.forEach(clearTimeout);
      cancelAnimationFrame(hintRaf);
      io?.disconnect();
      el.removeEventListener("touchstart", start);
      el.removeEventListener("touchmove", move);
      el.removeEventListener("touchend", end);
      el.removeEventListener("touchcancel", end);
    };
  }, [enabled, hint]);

  const layer = (ref, a, side) => a && (
    <div ref={ref} aria-hidden data-armed="false" style={{ background: a.color, color: "#fff", opacity: 0 }}  /* literal white: `text-white` follows the theme */
         className={`group pointer-events-none absolute inset-0 flex items-center ${side === "r" ? "justify-start pl-6" : "justify-end pr-6"}`}>
      <span className="flex flex-col items-center gap-1 text-[12px] font-semibold tracking-wide transition-transform duration-300 [transition-timing-function:cubic-bezier(0.32,0.72,0,1)] group-data-[armed=true]:scale-[1.18] motion-reduce:transition-none">
        {a.Icon && <a.Icon size={22} strokeWidth={2.5} />}
        {a.label}
      </span>
    </div>
  );

  return (
    <Tag ref={root} className={`relative overflow-hidden [touch-action:pan-y] ${className}`} {...rest}>
      {layer(bgR, right, "r")}
      {layer(bgL, left, "l")}
      <div ref={fg} className={`relative will-change-transform ${innerClassName}`}>{children}</div>
    </Tag>
  );
}
