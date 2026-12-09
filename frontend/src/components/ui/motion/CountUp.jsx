/**
 * CountUp (after React Bits'): a headline number counts up from zero the first time it is on screen.
 * It takes the already formatted value ("₱1,234,567", "92%", "PHP 4.2M", 18) and animates only the one number in it,
 * keeping the prefix, suffix, thousands separators and decimals. Anything else (two numbers, a date, an element) renders
 * as is. The frames write the text node directly, so React does not re-render 60 times; the final text is always the
 * value given. Used by the shared Figure and Tile (components/biz.jsx). Reduced motion: no count, the value shows.
 */
import { useLayoutEffect, useRef } from "react";
import { prefersReducedMotion } from "@/lib/motion";

const NUM = /-?\d[\d,]*(?:\.\d+)?/g;
const DURATION = 600;

function parse(text) {
  if (typeof text !== "string" && typeof text !== "number") return null;
  const s = String(text);
  const hits = s.match(NUM);
  if (!hits || hits.length !== 1 || /\d[:/]\d/.test(s)) return null;  // times and dates are not counts
  const raw = hits[0];
  const at = s.indexOf(raw);
  const n = Number(raw.replace(/,/g, ""));
  if (!Number.isFinite(n) || n === 0) return null;
  const dec = raw.includes(".") ? raw.split(".")[1].length : 0;
  return { pre: s.slice(0, at), post: s.slice(at + raw.length), n, dec, commas: raw.includes(",") };
}

const fmt = (p, v) => {
  const body = p.commas
    ? v.toLocaleString("en-US", { minimumFractionDigits: p.dec, maximumFractionDigits: p.dec })
    : v.toFixed(p.dec);
  return `${p.pre}${body}${p.post}`;
};

export default function CountUp({ value, className }) {
  const ref = useRef(null);
  const done = useRef(false);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || done.current) return undefined;
    const p = parse(value);
    if (!p) return undefined;  // nothing to count yet (loading dash); try again when the value arrives
    done.current = true;
    if (prefersReducedMotion() || typeof IntersectionObserver === "undefined") return undefined;
    const final = String(value);
    let raf = 0;
    let io = null;
    let started = false;
    let finished = false;
    const run = () => {
      started = true;
      const t0 = performance.now();
      const frame = (t) => {
        const k = Math.min(1, (t - t0) / DURATION);
        const e = 1 - (1 - k) ** 3;
        el.textContent = k < 1 ? fmt(p, p.n * e) : final;
        if (k < 1) raf = requestAnimationFrame(frame); else finished = true;
      };
      el.textContent = fmt(p, 0);
      raf = requestAnimationFrame(frame);
    };
    const r = el.getBoundingClientRect();
    if (r.bottom > 0 && r.top < window.innerHeight) run();
    else {
      io = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) { io.disconnect(); run(); } }, { threshold: 0.4 });
      io.observe(el);
    }
    // stopped part way (StrictMode's double run, a new value, unmount): put the real text back and let the next run count
    return () => {
      cancelAnimationFrame(raf);
      io?.disconnect();
      if (started && !finished) { el.textContent = final; done.current = false; }
      else if (!started) done.current = false;
    };
  }, [value]);
  return <span ref={ref} className={className}>{value}</span>;
}

export { parse as parseCount };
