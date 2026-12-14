/**
 * Slide to commit (after React Bits' SlideCommit), for the clock card and, from H2, payouts (where money leaves). The
 * whole thing is still a normal button: a tap, a click, Enter or Space commits as before. A knob sits at the left;
 * dragging it past ~80% of the track (finger or mouse) commits too, with a tick of haptics; letting go earlier springs
 * it back. A drag never also fires the click.
 *
 *   <SlideCommit onCommit={() => begin("in")} disabled={busy} icon={<Clock3 />} data-testid="feed-clock-in" className="...">
 *     Click to Clock-In
 *   </SlideCommit>
 *
 * P21 H1 upgrade: after a commit the knob spins while the work runs (when `onCommit` returns a promise); when the work
 * reports success (`true`) the track shows a "Done" pill for a moment, then everything resets. Props, test ids and the accessible name are unchanged. React Bits' spring
 * (`motion/react`) is a CSS transition here and its hugeicons are lucide's.
 * P21 H2, payouts (`requireSlide`): where money leaves (Mark payroll paid, release a cash advance, replenish petty cash,
 * release an approved payment) a click with the mouse or a tap no longer commits: the knob nudges to show it has to be
 * slid (mouse drag on a desktop, finger on a phone). Enter or Space still commits from the keyboard.
 *
 *   <SlideCommit requireSlide onCommit={pay} hint="Slide to pay, or press Enter">Mark paid</SlideCommit>
 *
 * Light and Off: the plain button (no knob, no spin; a click commits); the existing confirm steps still apply.
 */
import { forwardRef, useEffect, useId, useRef, useState } from "react";
import { Check, ChevronsRight, Loader2 } from "lucide-react";
import { haptic } from "@/lib/haptics";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const SPRING = "cubic-bezier(0.32, 0.72, 0, 1)";
const DONE_MS = 1200;

const SlideCommit = forwardRef(function SlideCommit({ onCommit, disabled, icon, className, children, knobClassName, doneLabel = "Done", requireSlide, hint = "Slide to confirm, or press Enter", ...props }, ref) {
  const { reduced } = useEffects();
  const hintId = useId();
  const [nudge, setNudge] = useState(0);
  const track = useRef(null);
  const knob = useRef(null);
  const label = useRef(null);
  const drag = useRef(null);
  const dragged = useRef(false);
  const alive = useRef(true);
  const [phase, setPhase] = useState("idle");  // idle | busy | done
  useEffect(() => () => { alive.current = false; }, []);

  const place = (x, animate) => {
    const k = knob.current;
    if (!k) return;
    k.style.transition = animate ? `transform 320ms ${SPRING}` : "none";
    k.style.transform = `translate3d(${x}px,0,0)`;
    if (label.current) {
      const max = drag.current?.max || 1;
      label.current.style.opacity = String(Math.max(0.15, 1 - x / max));
    }
  };
  const reset = () => { place(0, true); if (label.current) label.current.style.opacity = ""; };

  const run = () => {
    const out = onCommit?.();
    if (reduced) return;
    const back = () => { if (alive.current) { setPhase("idle"); reset(); } };
    const finish = (ok) => {
      if (!alive.current) return;
      // the pill only says Done when the work says so (`true`); a sheet that opened instead (or a cancel) just resets
      if (ok === true) { setPhase("done"); setTimeout(back, DONE_MS); } else back();
    };
    if (out && typeof out.then === "function") {
      setPhase("busy");
      Promise.resolve(out).then(finish, back);
    } else finish(out);
  };

  const down = (e) => {
    if (disabled || phase !== "idle") return;
    const t = track.current, k = knob.current;
    if (!t || !k) return;
    e.stopPropagation();
    k.setPointerCapture?.(e.pointerId);
    drag.current = { x0: e.clientX, max: t.clientWidth - k.offsetWidth - 8, x: 0, armed: false };
    dragged.current = false;
  };
  const move = (e) => {
    const d = drag.current;
    if (!d) return;
    const x = Math.min(d.max, Math.max(0, e.clientX - d.x0));
    if (Math.abs(x) > 6) dragged.current = true;
    d.x = x;
    const armed = x >= d.max * 0.8;
    if (armed !== d.armed) { d.armed = armed; haptic("tick"); }
    place(x, false);
  };
  const up = () => {
    const d = drag.current;
    drag.current = null;
    if (!d) return;
    if (d.armed) { place(d.max, true); run(); } else reset();
  };
  const click = (e) => {
    if (dragged.current) { dragged.current = false; e.preventDefault(); return; }
    if (phase !== "idle") { e.preventDefault(); return; }
    // a payout is slid, not clicked: a pointer click (detail > 0) only nudges the knob; Enter and Space (detail 0) commit
    if (requireSlide && !reduced && e.detail > 0) { e.preventDefault(); setNudge((n) => n + 1); haptic("tick"); return; }
    run();
  };

  const showKnob = !reduced;
  return (
    <>
    <button ref={(el) => { track.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }}
      type="button" disabled={disabled} onClick={click} aria-busy={phase === "busy" || undefined} data-phase={phase}
      aria-describedby={requireSlide && !reduced ? hintId : undefined} title={requireSlide && !reduced ? hint : undefined}
      data-slide={requireSlide && !reduced ? "required" : undefined}
      className={cn("relative overflow-hidden", className)} {...props}>
      {showKnob && (
        <span ref={knob} key={nudge} aria-hidden="true" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
          onAnimationEnd={(e) => e.currentTarget.classList.remove("jb-slide-nudge")}
          className={cn("absolute left-1 top-1 bottom-1 z-10 flex aspect-square cursor-grab items-center justify-center rounded-full bg-black/15 active:cursor-grabbing [touch-action:none]", nudge > 0 && "jb-slide-nudge", knobClassName)}>
          {phase === "busy" ? <Loader2 size={20} className="animate-spin" /> : phase === "done" ? <Check size={20} /> : <ChevronsRight size={20} />}
        </span>
      )}
      <span ref={label} className={cn("inline-flex items-center gap-2.5", showKnob && "pl-12", phase === "done" && "opacity-0")}>{icon}{children}</span>
      {phase === "done" && (
        <span aria-hidden className="jb-done-pill absolute inset-0 z-[5] flex items-center justify-center gap-1.5 font-semibold">
          <Check size={16} strokeWidth={3} /> {doneLabel}
        </span>
      )}
    </button>
    {/* the hint describes the button without becoming part of its name */}
    {requireSlide && !reduced && <span id={hintId} hidden>{hint}</span>}
    </>
  );
});

export default SlideCommit;
