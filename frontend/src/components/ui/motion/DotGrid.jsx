/**
 * Dot Grid (after React Bits' DotGrid), one of the two admin backgrounds (P21 H1): an even grid of faint dots; the ones
 * near the pointer swell, brighten and lean away from it, then ease back. Load it lazily (it is a canvas):
 *
 *   const DotGrid = lazy(() => import("@/components/ui/motion/DotGrid"));
 *
 * React Bits pushes dots with GSAP inertia; here each dot eases toward its target every frame, which reads the same at a
 * low intensity. Device pixel ratio capped at 1.5, paused while the tab is hidden, pointer tracked on the window (the
 * grid sits behind the page and never takes clicks). Renders nothing unless Motion and effects is Full.
 */
import { useEffect, useRef } from "react";
import { useEffects } from "@/lib/effects";
import useCanvasLoop from "@/components/ui/motion/useCanvasLoop";
import { cn } from "@/lib/utils";

const GAP = 28;
const RADIUS = 140;

function Canvas({ className, color = "31,153,221", base = 0.12 }) {
  const pointer = useRef({ x: -9999, y: -9999 });
  const dots = useRef([]);
  const canvasBox = useRef(null);
  useEffect(() => {
    const move = (e) => { pointer.current = { x: e.clientX, y: e.clientY }; };
    const out = () => { pointer.current = { x: -9999, y: -9999 }; };
    window.addEventListener("pointermove", move, { passive: true });
    document.addEventListener("pointerleave", out);
    return () => { window.removeEventListener("pointermove", move); document.removeEventListener("pointerleave", out); };
  }, []);
  const ref = useCanvasLoop((ctx, { w, h }) => {
    if (!dots.current.length || dots.current.w !== w || dots.current.h !== h) {
      const list = [];
      for (let y = GAP / 2; y < h; y += GAP) for (let x = GAP / 2; x < w; x += GAP) list.push({ x, y, ox: 0, oy: 0, s: 0 });
      list.w = w; list.h = h;
      dots.current = list;
    }
    const r = canvasBox.current?.getBoundingClientRect?.() || { left: 0, top: 0 };
    const px = pointer.current.x - r.left;
    const py = pointer.current.y - r.top;
    ctx.clearRect(0, 0, w, h);
    for (const d of dots.current) {
      const dx = d.x - px, dy = d.y - py;
      const dist = Math.hypot(dx, dy);
      const near = Math.max(0, 1 - dist / RADIUS);
      const tx = dist > 0 ? (dx / dist) * near * 8 : 0;
      const ty = dist > 0 ? (dy / dist) * near * 8 : 0;
      d.ox += (tx - d.ox) * 0.12; d.oy += (ty - d.oy) * 0.12; d.s += (near - d.s) * 0.12;
      ctx.beginPath();
      ctx.fillStyle = `rgba(${color},${base + d.s * 0.5})`;
      ctx.arc(d.x + d.ox, d.y + d.oy, 1.1 + d.s * 1.8, 0, Math.PI * 2);
      ctx.fill();
    }
  });
  return <canvas ref={(el) => { ref.current = el; canvasBox.current = el; }} aria-hidden data-ambient="dots" className={cn("pointer-events-none h-full w-full", className)} />;
}

export default function DotGrid(props) {
  const { level } = useEffects();
  if (level !== "full") return null;
  return <Canvas {...props} />;
}
