/**
 * Multi Step Loader (after Aceternity's), for the long runs: a small floating card that walks through what the server is
 * doing ("Reading attendance", "Working out the statutory deductions", ...) while the request runs. It is honest about
 * time, not about steps: the steps advance on a timer and stop at the last one until the work ends, then all tick.
 * It only shows when the work takes longer than a moment (DELAY_MS), so quick runs stay quiet, and it never blocks the
 * page (no backdrop; the run's own button is already busy). Status for screen readers through role="status".
 *
 *   const [steps, track] = useSteps();
 *   await track(["Reading attendance", "Computing pay", "Posting"], () => api.post(...));
 *   <MultiStepLoader {...steps} />
 *
 * The step being worked on is a Lattice Loader (cells turning, its own clock; P21 H2). Reduced motion: the list changes
 * without sliding and the lattice stands still.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useEffects } from "@/lib/effects";
import { Check } from "lucide-react";
import LatticeLoader from "@/components/ui/motion/LatticeLoader";
import { cn } from "@/lib/utils";

const DELAY_MS = 350;   // quicker than this: no card at all
const STEP_MS = 900;    // time per step before moving on
const HOLD_MS = 450;    // the all-done state stays this long

export function useSteps() {
  const [st, setSt] = useState({ open: false, steps: [], at: 0, done: false, title: "" });
  const timers = useRef([]);
  const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  useEffect(() => clear, []);
  const track = useCallback(async (steps, fn, title = "") => {
    clear();
    let shown = false;
    const t0 = setTimeout(() => {
      shown = true;
      setSt({ open: true, steps, at: 0, done: false, title });
      steps.slice(1).forEach((_, i) => timers.current.push(setTimeout(() => setSt((s) => ({ ...s, at: Math.min(i + 1, steps.length - 1) })), STEP_MS * (i + 1))));
    }, DELAY_MS);
    timers.current.push(t0);
    try {
      const r = await fn();
      clear();
      if (shown) {
        setSt((s) => ({ ...s, at: steps.length, done: true }));
        await new Promise((res) => { timers.current.push(setTimeout(res, HOLD_MS)); });
      }
      return r;
    } finally {
      clear();
      setSt((s) => ({ ...s, open: false }));
    }
  }, []);
  return [st, track];
}

export default function MultiStepLoader({ open, steps = [], at = 0, done, title }) {
  const { reduced: still, off } = useEffects();  // P21 H1: Motion and effects, not only the OS setting
  if (typeof document === "undefined") return null;
  return createPortal(
    // the motion library follows Motion and effects too (MotionConfig lives here, inside the lazy chunk, so `motion` stays out of main)
    <MotionConfig reducedMotion={still ? "always" : "never"}>
    <AnimatePresence>
      {open && (
        <motion.div role="status" aria-live="polite" data-testid="multi-step-loader"
          initial={{ opacity: 0, y: still ? 0 : 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: still ? 0 : 8 }}
          transition={off ? { duration: 0 } : { duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
          className="pointer-events-none fixed inset-x-0 bottom-[calc(var(--bottom-bar-h,0px)+1rem)] z-[90] flex justify-center px-4">
          <div className="surface-raised w-full max-w-sm rounded-2xl bg-panel p-4 shadow-2xl shadow-black/40">
            {title && <p className="mb-2 text-[13px] font-semibold text-white/55">{title}</p>}
            <ol className="relative h-[7.5rem] overflow-hidden [mask-image:linear-gradient(transparent,#000_22%,#000_78%,transparent)]">
              {steps.map((s, i) => {
                const d = i - Math.min(at, steps.length - 1);
                const state = done || i < at ? "done" : i === at ? "now" : "next";
                return (
                  <motion.li key={s} initial={false}
                    animate={{ y: (i - Math.min(at, steps.length - 1)) * 36 + 42, opacity: Math.max(0, 1 - Math.abs(d) * 0.35) }}
                    transition={still ? { duration: 0 } : { duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
                    className="absolute inset-x-0 top-0 flex h-9 items-center gap-2.5 text-[14px]">
                    {state === "now" ? <LatticeLoader quiet label={s} className="min-w-0 font-semibold text-white" /> : (
                      <>
                        <span className={cn("grid h-5 w-5 shrink-0 place-items-center rounded-full", state === "next" ? "bg-white/10" : "bg-jb text-black")}>
                          {state === "done" ? <Check size={12} strokeWidth={3} /> : null}
                        </span>
                        <span className={cn("truncate", state === "done" ? "text-white/70" : "text-white/45")}>{s}</span>
                      </>
                    )}
                  </motion.li>
                );
              })}
            </ol>
            <span className="sr-only">{done ? "Done" : steps[Math.min(at, steps.length - 1)]}</span>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
    </MotionConfig>,
    document.body,
  );
}
