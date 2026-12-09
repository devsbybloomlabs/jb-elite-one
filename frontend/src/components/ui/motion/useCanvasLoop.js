/**
 * One frame loop for the ambient canvases (GhostFibers, DotGrid, P21 H1): sizes the canvas to its box with the device
 * pixel ratio capped (1.5 by default), runs `draw(ctx, { w, h, t, dt })` each frame, and stops while the tab is hidden
 * or the canvas is off screen. Nothing runs unless the caller mounts it (they render nothing at Light and Off).
 */
import { useEffect, useRef } from "react";

export default function useCanvasLoop(draw, { dprCap = 1.5, setup } = {}) {
  const ref = useRef(null);
  const drawRef = useRef(draw);
  drawRef.current = draw;
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext?.("2d");
    if (!canvas || !ctx) return undefined;
    const dpr = Math.min(dprCap, window.devicePixelRatio || 1);
    const box = { w: 0, h: 0 };
    let raf = 0, last = 0, visible = true;
    const size = () => {
      const r = canvas.getBoundingClientRect();
      box.w = r.width; box.h = r.height;
      canvas.width = Math.max(1, Math.round(r.width * dpr));
      canvas.height = Math.max(1, Math.round(r.height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      setup?.(ctx, box);
    };
    const frame = (t) => {
      const dt = last ? Math.min(64, t - last) : 16;
      last = t;
      drawRef.current(ctx, { ...box, t, dt });
      raf = requestAnimationFrame(frame);
    };
    const start = () => { if (!raf && visible && document.visibilityState !== "hidden") { last = 0; raf = requestAnimationFrame(frame); } };
    const stop = () => { cancelAnimationFrame(raf); raf = 0; };
    const onVis = () => (document.visibilityState === "hidden" ? stop() : start());
    size();
    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(size) : null;
    ro?.observe(canvas);
    const io = typeof IntersectionObserver === "function"
      ? new IntersectionObserver(([e]) => { visible = !!e?.isIntersecting; if (visible) start(); else stop(); })
      : null;
    io?.observe(canvas);
    document.addEventListener("visibilitychange", onVis);
    start();
    return () => { stop(); ro?.disconnect(); io?.disconnect(); document.removeEventListener("visibilitychange", onVis); };
  }, [dprCap, setup]);
  return ref;
}
