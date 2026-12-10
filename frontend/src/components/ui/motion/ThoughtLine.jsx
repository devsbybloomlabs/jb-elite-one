/**
 * Thought Line (after React Bits' ThoughtLine), for JB AI's agent steps and, later, the lead studio planner. While the
 * work runs, one line breathes ("Looking at your approvals...") with a running clock and the live steps under it; when
 * it settles the steps fold into one line such as "Looked at 3 things, 4.2 s", which opens again on a click.
 *
 *   <ThoughtLine working={busy} label="Working" steps={[{ label: "Read the approvals inbox", status: "done" }]} />
 *
 * Steps: `{ label, status }` with status pending | running | done | failed (drawn with StatusMark). The fold is a real
 * disclosure button (`aria-expanded`). React Bits' `motion/react` breath and shimmer are CSS here; its hugeicons sparkle
 * is lucide's. Light and Off: the folded line from the start, no breath and no ticking clock.
 *
 * `children`, when given, is what the fold opens to instead of the plain step list (JB AI puts its step cards there).
 * `doneLabel` may be a function `(count, seconds | null) => text`. A line that never ran here (an earlier chat loaded
 * from history) shows no time unless `elapsed` is given.
 */
import { useEffect, useRef, useState } from "react";
import { ChevronDown, Sparkles } from "lucide-react";
import StatusMark from "@/components/ui/motion/StatusMark";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const fmt = (s) => `${s.toFixed(1)} s`;
const things = (n) => `${n} ${n === 1 ? "thing" : "things"}`;

export default function ThoughtLine({ working = true, label = "Working", doneLabel, steps = [], elapsed, defaultOpen = false, className, children, ...rest }) {
  const { reduced } = useEffects();
  const [open, setOpen] = useState(defaultOpen);
  const [took, setTook] = useState(elapsed ?? null);
  const start = useRef(typeof performance !== "undefined" ? performance.now() : 0);
  const ran = useRef(false);  // only a line that worked here may time itself
  const clock = useRef(null);

  useEffect(() => {
    if (!working) { setTook(elapsed ?? (ran.current ? (performance.now() - start.current) / 1000 : null)); return undefined; }
    ran.current = true;
    start.current = performance.now();
    setTook(null);
    if (reduced) return undefined;  // Light and Off: no ticking clock
    const tick = () => { if (clock.current) clock.current.textContent = fmt((performance.now() - start.current) / 1000); };
    tick();
    const t = setInterval(tick, 100);
    return () => clearInterval(t);
  }, [working, reduced, elapsed]);

  const live = working && !reduced;
  const count = steps.length;
  const summary = working ? label
    : typeof doneLabel === "function" ? doneLabel(count, took)
    : doneLabel || `Looked at ${things(count)}${took != null ? `, ${fmt(took)}` : ""}`;
  const showSteps = count > 0 && (live || open);
  return (
    <div className={cn("text-[14px]", className)} data-thought={live ? "live" : "folded"} {...rest}>
      <button type="button" aria-expanded={steps.length ? showSteps : undefined} disabled={!steps.length || live}
              onClick={() => setOpen((o) => !o)}
              className="group inline-flex max-w-full items-center gap-2 rounded-lg text-left text-white/75 hover:text-white disabled:cursor-default disabled:hover:text-white/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb">
        <Sparkles size={15} aria-hidden className={cn("shrink-0 text-jb-soft", live && "jb-breathe")} />
        <span className={cn("min-w-0 truncate", live && "jb-shiny")}>{summary}</span>
        {live && <span ref={clock} aria-hidden className="shrink-0 tabular-nums text-white/40">0.0 s</span>}
        {!live && steps.length > 0 && <ChevronDown size={14} aria-hidden className={cn("shrink-0 text-white/40 transition-transform", open && "rotate-180")} />}
      </button>
      <span className="sr-only" role="status">{working ? label : summary}</span>
      {showSteps && children && !live && <div className="mt-2">{children}</div>}
      {showSteps && (!children || live) && (
        <ol className="mt-2 flex flex-col gap-1.5 border-l border-white/10 pl-3">
          {steps.map((s, i) => (
            <li key={`${i}-${s.label}`} className={cn("flex items-center gap-2 text-[13px] text-white/65", live && "jb-ph-in")}>
              <StatusMark status={s.status || "done"} size={14} />
              <span className="min-w-0 truncate">{s.label}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
