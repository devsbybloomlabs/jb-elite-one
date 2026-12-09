/**
 * Stepper (after React Bits' Stepper), for the onboarding chapters (G) and later the payroll new-run and import wizards.
 * Numbered steps along the top (a check once done), the current step's content sliding in from the side it came from,
 * and Back / Continue (Complete on the last) underneath.
 *
 *   <Stepper onFinalStepCompleted={finish}>
 *     <Step title="Your day">...</Step>
 *     <Step title="Your team">...</Step>
 *   </Stepper>
 *
 * The indicators are buttons (jump back to a done step; ahead only when `linear` is false), the current one carries
 * `aria-current="step"`, and the content is a labelled region. `renderNext({ onClick, label, last })` swaps the Continue
 * button for another (onboarding uses the Specular Button). React Bits' hugeicons check is lucide's and its
 * `motion/react` slide is a CSS keyframe. Light and Off: steps change without the slide.
 */
import { Children, useState } from "react";
import { Check } from "lucide-react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

export function Step({ children }) {
  return <>{children}</>;
}

export default function Stepper({
  children, step, initialStep = 1, onStepChange, onFinalStepCompleted, linear = true, backButtonText = "Back",
  nextButtonText = "Continue", completeButtonText = "Complete", className, "aria-label": label = "Steps", renderNext,
}) {
  const steps = Children.toArray(children);
  const total = steps.length;
  const [inner, setInner] = useState(initialStep);
  const [dir, setDir] = useState(1);
  const [done, setDone] = useState(false);
  const current = Math.min(total, Math.max(1, step ?? inner));
  const { reduced } = useEffects();

  const go = (n) => {
    if (n < 1 || n > total || n === current) return;
    setDir(n > current ? 1 : -1);
    if (step === undefined) setInner(n);
    onStepChange?.(n);
  };
  const next = () => {
    if (current === total) { setDone(true); onFinalStepCompleted?.(); return; }
    go(current + 1);
  };
  const title = (i) => steps[i]?.props?.title || `Step ${i + 1}`;

  return (
    <div className={cn("flex flex-col gap-5", className)} data-stepper="">
      <ol aria-label={label} className="flex items-center gap-2">
        {steps.map((_, i) => {
          const n = i + 1;
          const state = done || n < current ? "done" : n === current ? "now" : "next";
          const reachable = !linear || n <= current;
          return (
            <li key={n} className="flex flex-1 items-center gap-2 last:flex-none">
              <button type="button" onClick={() => reachable && go(n)} disabled={!reachable} aria-current={state === "now" ? "step" : undefined}
                      aria-label={`${title(i)}${state === "done" ? ", done" : ""}`}
                      data-compact="" className={cn("hit-44 grid h-8 w-8 !min-h-0 !min-w-0 shrink-0 place-items-center rounded-full text-[13px] font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb disabled:cursor-default",
                        state === "next" ? "bg-white/[0.08] text-white/55" : "bg-jb text-black")}>
                {state === "done" ? <Check size={15} strokeWidth={3} aria-hidden /> : n}
              </button>
              {n < total && <span aria-hidden className={cn("h-0.5 flex-1 rounded-full transition-colors duration-300", n < current || done ? "bg-jb" : "bg-white/[0.1]")} />}
            </li>
          );
        })}
      </ol>
      <section key={current} aria-label={title(current - 1)} className={cn("min-h-0", !reduced && (dir > 0 ? "jb-step-in-right" : "jb-step-in-left"))}>
        {steps[current - 1]}
      </section>
      {!done && (
        <div className="flex items-center justify-between gap-3">
          {current > 1
            ? <button type="button" onClick={() => go(current - 1)} className="rounded-full px-4 py-2 text-[14px] font-semibold text-white/70 hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb">{backButtonText}</button>
            : <span />}
          {renderNext ? renderNext({ onClick: next, label: current === total ? completeButtonText : nextButtonText, last: current === total }) : (
            <button type="button" onClick={next} className="rounded-full bg-jb px-5 py-2 text-[14px] font-semibold text-black focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb focus-visible:ring-offset-2">
              {current === total ? completeButtonText : nextButtonText}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
