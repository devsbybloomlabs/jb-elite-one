"use client";

// Adapted from Aceternity UI "Timeline" (ui.aceternity.com/components/timeline).
// JB version: the rail fills in JB blue as the visitor scrolls. A passive scroll listener and one rAF write a
// scaleY transform (no layout work, and no motion library on this page: it would cost ~45 kB here). Entries are an
// ordered list and rise in once (useReveal). Reduced motion or no JavaScript: the rail is shown full.
import { useEffect, useRef } from "react";
import { useReveal } from "./useReveal";

export type TimelineEntry = { when: string; title: string; body: string };

export function Timeline({ entries, label }: { entries: TimelineEntry[]; label: string }) {
  const rail = useRef<HTMLDivElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const list = useReveal<HTMLOListElement>();

  useEffect(() => {
    const box = rail.current;
    const bar = fill.current;
    if (!box || !bar || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    const update = () => {
      raf = 0;
      const r = box.getBoundingClientRect();
      const vh = window.innerHeight;
      // 0 when the top of the list reaches 70% of the screen, 1 when its end reaches the middle.
      const k = (vh * 0.7 - r.top) / (r.height - vh * 0.5 + vh * 0.7);
      bar.style.transform = `scaleY(${Math.max(0, Math.min(1, k))})`;
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div ref={rail} className="relative">
      <div aria-hidden="true" className="absolute bottom-0 left-[11px] top-0 w-0.5 bg-mist md:left-[calc(25%+11px)]">
        <div ref={fill} className="h-full w-full origin-top bg-jb" />
      </div>
      <ol aria-label={label} ref={list} className="space-y-14 md:space-y-24">
        {entries.map((e) => (
          <li key={e.when + e.title} data-reveal className="relative grid gap-3 pl-12 md:grid-cols-4 md:gap-10 md:pl-0">
            <span aria-hidden="true" className="absolute left-0 top-1.5 flex h-6 w-6 items-center justify-center bg-white md:left-[25%]">
              <span className="h-3 w-3 bg-jb" />
            </span>
            <p className="text-lg font-semibold text-jb-deep md:sticky md:top-28 md:self-start md:pr-12 md:text-right md:text-2xl">{e.when}</p>
            <div className="md:col-span-3 md:pl-16">
              <h3 className="text-2xl font-bold tracking-display md:text-4xl">{e.title}</h3>
              <p className="mt-3 max-w-2xl text-lg text-muted">{e.body}</p>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
