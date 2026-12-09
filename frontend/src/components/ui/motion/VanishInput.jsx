/**
 * Placeholders and Vanish Input (after Aceternity's), as two light add-ons around an ordinary <input>, so the input keeps
 * its id, label, test id and every handler:
 *
 *   const vanish = useRef(null);
 *   <div className="relative min-w-0 flex-1">
 *     <input ... placeholder="Ask JB AI anything" className="... placeholder:text-transparent" />
 *     <CyclingPlaceholder items={[...]} show={!text} className="text-[18px] text-white/40" />
 *     <Vanish ref={vanish} />
 *   </div>
 *   ...on submit: vanish.current?.go(inputEl); then clear the text as before
 *
 * CyclingPlaceholder rotates example questions (every 3 s, paused in a hidden tab) where the placeholder sits; the input's
 * own placeholder stays for assistive tech but is made transparent. Vanish copies the sent text onto a canvas laid over
 * the input and lets it drift apart for about half a second while the real input is already empty. The text is only
 * drawn on submit, never per keystroke. Reduced motion: the first placeholder stays put and nothing vanishes.
 */
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { prefersReducedMotion } from "@/lib/motion";
import { cn } from "@/lib/utils";

export function CyclingPlaceholder({ items, show, className, every = 3000 }) {
  const [i, setI] = useState(0);
  const still = prefersReducedMotion();
  useEffect(() => {
    if (still || !show || items.length < 2) return undefined;
    const t = setInterval(() => { if (document.visibilityState === "visible") setI((n) => (n + 1) % items.length); }, every);
    return () => clearInterval(t);
  }, [still, show, items.length, every]);
  if (!show || !items.length) return null;
  return (
    <span aria-hidden="true" className={cn("pointer-events-none absolute inset-0 flex items-center overflow-hidden", className)}>
      <span key={i} className="jb-ph-in block truncate">{items[i % items.length]}</span>
    </span>
  );
}

export const Vanish = forwardRef(function Vanish(_, ref) {
  const canvas = useRef(null);
  const raf = useRef(0);
  useEffect(() => () => cancelAnimationFrame(raf.current), []);
  useImperativeHandle(ref, () => ({
    go(input) {
      const c = canvas.current;
      const text = input?.value || "";
      if (!c || !text.trim() || prefersReducedMotion()) return;
      const cs = getComputedStyle(input);
      const box = input.getBoundingClientRect();
      const host = c.parentElement.getBoundingClientRect();
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.ceil(box.width), h = Math.ceil(box.height);
      c.style.left = `${box.left - host.left}px`;
      c.style.top = `${box.top - host.top}px`;
      c.style.width = `${w}px`;
      c.style.height = `${h}px`;
      c.width = w * dpr; c.height = h * dpr;
      const ctx = c.getContext("2d", { willReadFrequently: true });
      if (!ctx) return;
      ctx.scale(dpr, dpr);
      ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      ctx.fillStyle = cs.color;
      ctx.textBaseline = "middle";
      const x0 = parseFloat(cs.paddingLeft) || 0;
      ctx.fillText(text, x0 - input.scrollLeft, h / 2);
      // sample the drawn text into particles (every other pixel keeps it cheap)
      const img = ctx.getImageData(0, 0, c.width, c.height).data;
      const pts = [];
      const gap = 2;
      for (let y = 0; y < c.height; y += gap) {
        for (let x = 0; x < c.width; x += gap) {
          const a = img[(y * c.width + x) * 4 + 3];
          if (a > 80) pts.push({ x: x / dpr, y: y / dpr, r: gap / dpr, vx: 0, vy: 0 });
        }
      }
      const color = cs.color;
      let edge = pts.reduce((m, p) => (p.x > m ? p.x : m), 0);
      cancelAnimationFrame(raf.current);
      const frame = () => {
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = color;
        let alive = 0;
        for (const p of pts) {
          if (p.r <= 0) continue;
          if (p.x > edge) {  // the sweep runs right to left: letters past it break up and drift
            p.vx += (Math.random() - 0.5) * 0.6; p.vy += (Math.random() - 0.5) * 0.6;
            p.x += p.vx; p.y += p.vy; p.r -= 0.05 + Math.random() * 0.05;
          }
          if (p.r > 0) { alive += 1; ctx.fillRect(p.x, p.y, p.r, p.r); }
        }
        edge -= 18;
        if (alive) raf.current = requestAnimationFrame(frame);
        else ctx.clearRect(0, 0, w, h);
      };
      raf.current = requestAnimationFrame(frame);
    },
  }), []);
  return <canvas ref={canvas} aria-hidden="true" className="pointer-events-none absolute left-0 top-0" width={0} height={0} />;
});
