/**
 * Lattice Loader (after React Bits' LatticeLoader): a 3 x 3 lattice of cells that light in turn around the edge while
 * something works, a label, and a clock that counts the seconds. For the JB AI working row, the steps inside
 * MultiStepLoader, the welcome's loading line and page loads over 600 ms.
 *
 *   <LatticeLoader label="JB AI is working" />                  // status="working"
 *   <LatticeLoader status="done" elapsed={4.2} />               // "Done in 4.2 s"
 *
 * `role="status"`: the label is announced once, not every tick (`quiet` drops the role where an outer status already
 * speaks, as in MultiStepLoader). Light and Off: the cells stand still (the middle one lit) and the clock still counts.
 */
import { useEffect, useRef, useState } from "react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

// the order the edge cells light in (an orbit); the middle cell is the steady centre
const ORBIT = [0, 1, 2, 5, 8, 7, 6, 3];
const STEP_MS = 90;
const fmt = (s) => `${s.toFixed(1)} s`;

export default function LatticeLoader({ label = "Working", doneLabel = "Done in", errorLabel = "Stopped after", status = "working", elapsed, showTimer = true, quiet = false, className, ...rest }) {
  const { reduced } = useEffects();
  const clock = useRef(null);
  const started = useRef(typeof performance !== "undefined" ? performance.now() : 0);
  const [final, setFinal] = useState(elapsed ?? null);

  useEffect(() => {
    if (status !== "working") {
      setFinal(elapsed ?? (performance.now() - started.current) / 1000);
      return undefined;
    }
    started.current = performance.now() - (elapsed ?? 0) * 1000;
    setFinal(null);
    const tick = () => { if (clock.current) clock.current.textContent = fmt((performance.now() - started.current) / 1000); };
    tick();
    const t = setInterval(tick, 100);
    return () => clearInterval(t);
  }, [status, elapsed]);

  const working = status === "working";
  const tone = status === "done" ? "text-emerald-400" : status === "failed" ? "text-red-400" : "text-jb";
  const text = working ? label : `${status === "failed" ? errorLabel : doneLabel} ${fmt(final ?? 0)}`;
  return (
    <span {...(quiet ? {} : { role: "status", "aria-live": "polite" })} data-lattice-loader={status} className={cn("inline-flex items-center gap-2.5 text-[14px] text-white/75", className)} {...rest}>
      <span aria-hidden className={cn("grid shrink-0 grid-cols-3 gap-[2px]", tone)} data-lattice={working && !reduced ? "moving" : "still"}>
        {Array.from({ length: 9 }, (_, i) => {
          const order = ORBIT.indexOf(i);
          const lit = !working || i === 4;
          return (
            <span key={i} className={cn("block h-[5px] w-[5px] rounded-full bg-current", lit ? "opacity-100" : "opacity-20", working && !reduced && order >= 0 && "jb-lattice-cell")}
                  style={working && !reduced && order >= 0 ? { animationDelay: `${order * STEP_MS}ms`, animationDuration: `${ORBIT.length * STEP_MS}ms` } : undefined} />
          );
        })}
      </span>
      <span className="min-w-0 truncate">{text}</span>
      {working && showTimer && <span ref={clock} aria-hidden className="tabular-nums text-white/45">0.0 s</span>}
    </span>
  );
}
