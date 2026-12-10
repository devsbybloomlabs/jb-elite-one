/**
 * Timeline (after Aceternity's), sized for history inside a card: a thin rail down the left that draws itself in when
 * the list first comes into view, with a dot per entry that pops in turn. The rail and dots are decoration (aria-hidden);
 * the list stays an <ol> of whatever each entry renders.
 *
 *   <Timeline items={steps.map((s) => ({ key: s.id, tone: "green" | "red" | "blue" | "amber" | "muted", content: <...> }))} />
 *
 * `tone: "blue"` with `now` marks the current step (a soft pulse ring). `mark` (P21 H2): a node drawn in place of the
 * dot, a `StatusMark` for approval steps (done tick, rejected cross, the waiting step's turning arc, a dashed ring for
 * the steps to come). Used on the Sign-off Desk approval chain, the expense claim approvals and a ticket's machine
 * history. Reduced motion: the rail and dots are simply there.
 */
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

const DOT = {
  green: "bg-emerald-400", red: "bg-red-400", blue: "bg-jb", amber: "bg-amber-400", muted: "bg-white/25",
};

export default function Timeline({ items = [], className, dense }) {
  const ref = useRef(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setSeen(true); return undefined; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } }, { threshold: 0.15 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <ol ref={ref} data-seen={seen || undefined} className={cn("jb-timeline relative", dense ? "space-y-2" : "space-y-3", className)}>
      <span aria-hidden className="jb-timeline-rail absolute bottom-2 left-[7px] top-2 w-px origin-top bg-gradient-to-b from-jb/70 via-white/15 to-white/5" />
      {items.map((it, i) => (
        <li key={it.key ?? i} className="relative pl-7">
          {it.mark ? (
            <span className="absolute -left-[1px] top-[0.1rem] z-[1] grid place-items-center rounded-full bg-ink-800">{it.mark}</span>
          ) : (
            <span aria-hidden style={{ animationDelay: `${120 + i * 70}ms` }}
              className={cn("jb-timeline-dot absolute left-[3px] top-[0.4rem] h-[9px] w-[9px] rounded-full ring-4 ring-ink-800", DOT[it.tone] || DOT.muted, it.now && "jb-timeline-now")} />
          )}
          {it.content}
        </li>
      ))}
    </ol>
  );
}
