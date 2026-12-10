/**
 * Page load indicator (P21 H2): a Lattice Loader that shows only when a load has taken longer than 600 ms, so quick
 * loads stay quiet and slow ones say something is happening (with a clock). It never moves the layout:
 *
 *   <PageLoad />                       // a row of fixed height, where "Loading…" used to be (DataTable)
 *   <div className="relative"><Skeleton /><PageLoad overlay /></div>   // centred over a skeleton, no extra height
 *
 * The lattice is mounted from the start but hidden until the wait is over, so its clock counts from the start of the
 * load and the box is already its final size. Light and Off: the lattice stands still, the clock still counts.
 */
import { useEffect, useState } from "react";
import LatticeLoader from "@/components/ui/motion/LatticeLoader";
import { cn } from "@/lib/utils";

export const SLOW_MS = 600;

/** True once `active` has stayed true for `ms`; false again as soon as it is not. */
export function useSlow(active = true, ms = SLOW_MS) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) { setSlow(false); return undefined; }
    const t = setTimeout(() => setSlow(true), ms);
    return () => clearTimeout(t);
  }, [active, ms]);
  return slow;
}

export default function PageLoad({ label = "Loading", after = SLOW_MS, overlay = false, className }) {
  const slow = useSlow(true, after);
  return (
    <div data-page-load={slow ? "slow" : "wait"} aria-busy="true"
         className={cn(overlay ? "pointer-events-none absolute inset-0 z-[1] grid place-items-center" : "grid place-items-center px-4 py-10", className)}>
      <LatticeLoader label={label} className={cn(overlay && "rounded-full bg-ink-900/80 px-3 py-1.5", !slow && "invisible")} />
    </div>
  );
}
