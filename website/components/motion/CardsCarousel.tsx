"use client";

// Adapted from Aceternity UI "Apple Cards Carousel" (ui.aceternity.com/components/apple-cards-carousel).
// JB version: each card is a plain link to its product page (no modal, so no focus trap to get wrong), scroll snap,
// 44px arrow buttons with names, cards rise in once as they scroll into view (useReveal). Reduced motion: no rise.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useReveal } from "./useReveal";

export type CarouselCard = { href: string; category: string; title: string; summary: string };

const Arrow = ({ flip }: { flip?: boolean }) => (
  <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false" className={flip ? "rotate-180" : ""}>
    <path d="M5 12h14M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="square" />
  </svg>
);

export function CardsCarousel({ cards, label }: { cards: CarouselCard[]; label: string }) {
  const row = useReveal<HTMLUListElement>();
  const [canLeft, setCanLeft] = useState(false);
  const [canRight, setCanRight] = useState(true);

  const check = useCallback(() => {
    const el = row.current;
    if (!el) return;
    setCanLeft(el.scrollLeft > 4);
    setCanRight(el.scrollLeft < el.scrollWidth - el.clientWidth - 4);
  }, [row]);

  useEffect(() => {
    check();
    window.addEventListener("resize", check);
    return () => window.removeEventListener("resize", check);
  }, [check]);

  const scroll = (dir: 1 | -1) => {
    const el = row.current;
    if (!el) return;
    const step = Math.max(280, Math.round(el.clientWidth * 0.8));
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollBy({ left: dir * step, behavior: reduce ? "auto" : "smooth" });
  };

  return (
    <div className="relative">
      <ul
        ref={row}
        onScroll={check}
        aria-label={label}
        className="-mx-4 flex snap-x snap-mandatory scroll-pl-4 md:scroll-pl-10 gap-4 overflow-x-auto px-4 pb-4 [scrollbar-width:none] md:-mx-10 md:px-10 [&::-webkit-scrollbar]:hidden"
      >
        {cards.map((c) => (
          <li key={c.href + c.title} data-reveal className="snap-start">
            <Link
              href={c.href}
              className="group relative flex h-[22rem] w-[16rem] flex-col justify-between overflow-hidden bg-ink p-7 text-white transition-transform duration-200 hover:-translate-y-1 md:h-[28rem] md:w-[22rem]"
            >
              <span aria-hidden="true" className="absolute inset-x-0 top-0 h-1 origin-left scale-x-0 bg-jb transition-transform duration-300 group-hover:scale-x-100 group-focus-visible:scale-x-100" />
              <span>
                <span className="block text-sm font-medium text-white/75">{c.category}</span>
                <span className="mt-3 block text-2xl font-bold leading-tight tracking-display md:text-3xl">{c.title}</span>
              </span>
              <span>
                <span className="block text-base text-white/80">{c.summary}</span>
                <span className="mt-6 inline-flex items-center gap-2 font-semibold text-jb">
                  View range <Arrow />
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex justify-end gap-2">
        <button
          type="button"
          onClick={() => scroll(-1)}
          disabled={!canLeft}
          aria-label="Previous products"
          className="flex h-11 w-11 items-center justify-center bg-ink text-white transition-colors hover:bg-jb hover:text-ink disabled:opacity-30 disabled:hover:bg-ink disabled:hover:text-white"
        >
          <Arrow flip />
        </button>
        <button
          type="button"
          onClick={() => scroll(1)}
          disabled={!canRight}
          aria-label="Next products"
          className="flex h-11 w-11 items-center justify-center bg-ink text-white transition-colors hover:bg-jb hover:text-ink disabled:opacity-30 disabled:hover:bg-ink disabled:hover:text-white"
        >
          <Arrow />
        </button>
      </div>
    </div>
  );
}
