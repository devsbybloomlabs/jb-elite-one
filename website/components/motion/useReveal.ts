"use client";

// Rise-in for children marked [data-reveal] as they scroll into view, once each.
// Server HTML shows everything: only children still below the fold when the script runs get hidden ("armed"), so
// nothing flickers, nothing stays hidden without JavaScript, and reduced motion skips it entirely. CSS in globals.css.
import { useEffect, useRef } from "react";

export function useReveal<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  useEffect(() => {
    const root = ref.current;
    if (!root || typeof IntersectionObserver === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const items = Array.from(root.querySelectorAll<HTMLElement>("[data-reveal]")).filter((el) => {
      const r = el.getBoundingClientRect();
      return r.top > vh || r.left > vw; // already on screen: leave it alone
    });
    if (!items.length) return;
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      },
      { threshold: 0.15, root: null },
    );
    items.forEach((el, i) => {
      el.style.setProperty("--reveal-delay", `${Math.min(i % 6, 5) * 70}ms`);
      el.classList.add("is-armed");
      io.observe(el);
    });
    return () => {
      io.disconnect();
      items.forEach((el) => el.classList.remove("is-armed", "is-in"));
    };
  }, []);
  return ref;
}
