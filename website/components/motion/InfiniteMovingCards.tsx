"use client";

// Adapted from Aceternity UI "Infinite Moving Cards" (ui.aceternity.com/components/infinite-moving-cards).
// JB version: pure CSS animation (no motion library), the second copy is rendered by React and hidden from assistive
// tech, a Pause button for WCAG 2.2.2, pauses on hover and keyboard focus, and under reduced motion the cards sit
// still in a wrapping row with no duplicate.
import { useState } from "react";

export type MovingCard = { quote: string; name: string; title: string };

export function InfiniteMovingCards({
  items,
  label,
  speed = "slow",
  direction = "left",
}: {
  items: MovingCard[];
  label: string;
  speed?: "normal" | "slow";
  direction?: "left" | "right";
}) {
  const [paused, setPaused] = useState(false);
  const card = (item: MovingCard, i: number, dup: boolean) => (
    <li
      key={`${dup ? "d" : "o"}-${i}`}
      aria-hidden={dup || undefined}
      className={`marquee-card w-[300px] shrink-0 border-l-4 border-jb bg-steel px-7 py-6 text-white md:w-[420px] ${dup ? "marquee-dup" : ""}`}
    >
      <figure className="m-0">
        <blockquote className="text-lg leading-relaxed text-white/90">{item.quote}</blockquote>
        <figcaption className="mt-5 text-sm text-white/75">
          <span className="block font-semibold text-white">{item.name}</span>
          {item.title}
        </figcaption>
      </figure>
    </li>
  );
  return (
    <div
      className="marquee relative"
      data-paused={paused || undefined}
      style={
        {
          "--marquee-duration": speed === "slow" ? "80s" : "45s",
          "--marquee-direction": direction === "left" ? "normal" : "reverse",
        } as React.CSSProperties
      }
    >
      <div className="marquee-viewport overflow-hidden">
        <ul aria-label={label} className="marquee-track flex w-max gap-4 py-2">
          {items.map((it, i) => card(it, i, false))}
          {items.map((it, i) => card(it, i, true))}
        </ul>
      </div>
      <button
        type="button"
        onClick={() => setPaused((p) => !p)}
        aria-pressed={paused}
        className="marquee-toggle mt-6 inline-flex min-h-11 items-center gap-2 px-1 text-sm font-medium text-white/80 underline decoration-jb decoration-2 underline-offset-4 hover:text-white"
      >
        {paused ? "Play" : "Pause"} moving quotes
      </button>
    </div>
  );
}
