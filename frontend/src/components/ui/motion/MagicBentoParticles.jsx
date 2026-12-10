/**
 * Magic Bento's particles (after React Bits' MagicBento particle field): a lazy chunk. A handful of JB blue motes rise
 * and fade inside the hovered card. Mounted only while a card is hovered on a desktop at Full; stops when the tab is
 * hidden; device pixel ratio capped at 1.5. Drawn under the card's content (the card isolates, so -z-[1] stays inside it).
 */
import { useEffect, useRef } from "react";

const COUNT = 14;

export default function MagicBentoParticles() {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext?.("2d");
    if (!canvas || !ctx) return undefined;
    const dpr = Math.min(1.5, window.devicePixelRatio || 1);
    let w = 0, h = 0, raf = 0;
    const size = () => {
      const r = canvas.getBoundingClientRect();
      w = r.width; h = r.height;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    size();
    const motes = Array.from({ length: COUNT }, () => ({ x: Math.random() * w, y: h + Math.random() * h, r: 0.8 + Math.random() * 1.6, v: 0.25 + Math.random() * 0.6, a: 0 }));
    const frame = () => {
      ctx.clearRect(0, 0, w, h);
      for (const m of motes) {
        m.y -= m.v; m.a = Math.min(1, m.a + 0.02);
        if (m.y < -4) { m.y = h + 4; m.x = Math.random() * w; m.a = 0; }
        ctx.beginPath();
        ctx.fillStyle = `rgba(31,153,221,${0.55 * m.a * Math.min(1, m.y / (h * 0.6))})`;
        ctx.arc(m.x, m.y, m.r, 0, Math.PI * 2);
        ctx.fill();
      }
      if (document.visibilityState !== "hidden") raf = requestAnimationFrame(frame);
    };
    const wake = () => { if (document.visibilityState !== "hidden") { cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); } };
    raf = requestAnimationFrame(frame);
    document.addEventListener("visibilitychange", wake);
    return () => { cancelAnimationFrame(raf); document.removeEventListener("visibilitychange", wake); };
  }, []);
  return <canvas ref={ref} aria-hidden data-bento-particles="" className="pointer-events-none absolute inset-0 -z-[1] h-full w-full rounded-[inherit]" />;
}
