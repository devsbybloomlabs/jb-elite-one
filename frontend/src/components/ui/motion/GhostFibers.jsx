/**
 * Ghost Fibers (after React Bits' GhostFibers), one of the two admin backgrounds (P21 H1): long, faint JB blue fibres
 * drift and sway behind the page like strands in slow water. Load it lazily (it is a canvas):
 *
 *   const GhostFibers = lazy(() => import("@/components/ui/motion/GhostFibers"));
 *
 * Low intensity on purpose (it sits under the glass bars), device pixel ratio capped at 1.5, paused while the tab is
 * hidden. React Bits renders it with WebGL shaders; this is a 2D canvas with the same idea at a fraction of the cost.
 * Renders nothing unless Motion and effects is Full.
 */
import { useEffects } from "@/lib/effects";
import useCanvasLoop from "@/components/ui/motion/useCanvasLoop";
import { cn } from "@/lib/utils";

const FIBERS = 9;
const STEPS = 48;

function Canvas({ className, color = "31,153,221", intensity = 0.16 }) {
  const seeds = Array.from({ length: FIBERS }, (_, i) => ({ y: (i + 0.5) / FIBERS, amp: 0.05 + ((i * 37) % 9) / 100, speed: 0.00006 + ((i * 13) % 7) / 100000, phase: i * 1.7 }));
  const ref = useCanvasLoop((ctx, { w, h, t }) => {
    ctx.clearRect(0, 0, w, h);
    ctx.lineWidth = 1.2;
    for (const f of seeds) {
      const grad = ctx.createLinearGradient(0, 0, w, 0);
      grad.addColorStop(0, `rgba(${color},0)`);
      grad.addColorStop(0.5, `rgba(${color},${intensity})`);
      grad.addColorStop(1, `rgba(${color},0)`);
      ctx.strokeStyle = grad;
      ctx.beginPath();
      for (let s = 0; s <= STEPS; s += 1) {
        const x = (s / STEPS) * w;
        const k = s / STEPS;
        const y = (f.y + f.amp * Math.sin(k * 5.2 + t * f.speed * 6 + f.phase) + 0.02 * Math.sin(k * 17 + t * f.speed * 11)) * h;
        if (s === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
  });
  return <canvas ref={ref} aria-hidden data-ambient="fibers" className={cn("pointer-events-none h-full w-full", className)} />;
}

export default function GhostFibers(props) {
  const { level } = useEffects();
  if (level !== "full") return null;
  return <Canvas {...props} />;
}
