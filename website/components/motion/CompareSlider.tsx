"use client";

// Adapted from Aceternity UI "Compare" (ui.aceternity.com/components/compare), without the sparkles (tsparticles).
// JB version: the handle is a real range input (keyboard, screen readers, touch), the "before" layer is clipped with
// clip-path so nothing reflows, and on first view the handle sweeps once to show it moves. Reduced motion: no sweep.
import { ReactNode, useEffect, useRef, useState } from "react";

export function CompareSlider({
  before,
  after,
  beforeLabel = "Before",
  afterLabel = "After",
  label,
  ratio = "16/9",
}: {
  before: ReactNode;
  after: ReactNode;
  beforeLabel?: string;
  afterLabel?: string;
  label: string;
  ratio?: string;
}) {
  const [pos, setPos] = useState(50);
  const touched = useRef(false);
  const box = useRef<HTMLDivElement>(null);

  // One hint sweep the first time the slider is half on screen, unless the visitor already moved it.
  useEffect(() => {
    const el = box.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return;
        io.disconnect();
        const start = performance.now();
        const D = 1100;
        const step = (t: number) => {
          if (touched.current) return;
          const k = Math.min(1, (t - start) / D);
          // 50 -> 72 -> 50, eased
          setPos(50 + 22 * Math.sin(Math.PI * k) * (1 - 0.15 * k));
          if (k < 1) raf = requestAnimationFrame(step);
          else setPos(50);
        };
        raf = requestAnimationFrame(step);
      },
      { threshold: 0.5 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div ref={box} className="compare relative w-full select-none overflow-hidden bg-ink" style={{ aspectRatio: ratio }}>
      <div className="absolute inset-0">{after}</div>
      <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
        {before}
      </div>
      <span className="pointer-events-none absolute left-3 top-3 bg-ink/80 px-2 py-1 text-sm font-semibold text-white">{beforeLabel}</span>
      <span className="pointer-events-none absolute right-3 top-3 bg-jb px-2 py-1 text-sm font-semibold text-ink">{afterLabel}</span>
      <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 w-0.5 bg-jb" style={{ left: `${pos}%` }}>
        <span className="compare-knob absolute left-1/2 top-1/2 flex h-11 w-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center bg-jb text-ink">
          <svg viewBox="0 0 24 24" width="20" height="20" focusable="false">
            <path d="M9 6l-6 6 6 6M15 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="square" />
          </svg>
        </span>
      </div>
      <input
        type="range"
        min={0}
        max={100}
        step={1}
        value={Math.round(pos)}
        aria-label={label}
        aria-valuetext={`${Math.round(pos)}% ${beforeLabel.toLowerCase()}`}
        onChange={(e) => {
          touched.current = true;
          setPos(Number(e.target.value));
        }}
        onPointerDown={() => {
          touched.current = true;
        }}
        className="compare-range absolute inset-0 h-full w-full cursor-ew-resize opacity-0"
        style={{ touchAction: "pan-y" }}
      />
    </div>
  );
}
