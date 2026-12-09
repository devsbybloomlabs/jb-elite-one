/**
 * Slide to commit (after React Bits' SlideCommit), for the phone clock card. The whole thing is still a normal button:
 * a tap, Enter or Space commits as before. On a touch screen a knob sits at the left; dragging it past ~80% of the track
 * commits too (with a tick of haptics), letting go earlier springs it back. A drag never also fires the tap.
 *
 *   <SlideCommit onCommit={() => begin("in")} disabled={busy} icon={<Clock3 />} data-testid="feed-clock-in" className="...">
 *     Click to Clock-In
 *   </SlideCommit>
 *
 * Mouse and keyboard users get the plain button (no knob). Reduced motion: the knob jumps back instead of springing.
 */
import { forwardRef, useEffect, useRef, useState } from "react";
import { ChevronsRight } from "lucide-react";
import { haptic } from "@/lib/haptics";
import { prefersReducedMotion } from "@/lib/motion";
import { cn } from "@/lib/utils";

const coarse = () => typeof window !== "undefined" && !!window.matchMedia?.("(pointer: coarse)").matches;
const SPRING = "cubic-bezier(0.32, 0.72, 0, 1)";

const SlideCommit = forwardRef(function SlideCommit({ onCommit, disabled, icon, className, children, knobClassName, ...props }, ref) {
  const [touch, setTouch] = useState(false);
  useEffect(() => { setTouch(coarse()); }, []);
  const track = useRef(null);
  const knob = useRef(null);
  const label = useRef(null);
  const drag = useRef(null);
  const dragged = useRef(false);

  const place = (x, animate) => {
    const k = knob.current;
    if (!k) return;
    k.style.transition = animate && !prefersReducedMotion() ? `transform 320ms ${SPRING}` : "none";
    k.style.transform = `translate3d(${x}px,0,0)`;
    if (label.current) {
      const max = drag.current?.max || 1;
      label.current.style.opacity = String(Math.max(0.15, 1 - x / max));
    }
  };
  const down = (e) => {
    if (disabled) return;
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
    if (d.armed) {
      place(d.max, true);
      onCommit?.();
      setTimeout(() => { place(0, true); if (label.current) label.current.style.opacity = ""; }, 900);
    } else {
      place(0, true);
      if (label.current) label.current.style.opacity = "";
    }
  };
  const click = (e) => {
    if (dragged.current) { dragged.current = false; e.preventDefault(); return; }
    onCommit?.();
  };

  return (
    <button ref={(el) => { track.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }}
      type="button" disabled={disabled} onClick={click} className={cn("relative overflow-hidden", className)} {...props}>
      {touch && (
        <span ref={knob} aria-hidden="true" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
          className={cn("absolute left-1 top-1 bottom-1 z-10 flex aspect-square items-center justify-center rounded-full bg-black/15 [touch-action:none]", knobClassName)}>
          <ChevronsRight size={20} />
        </span>
      )}
      <span ref={label} className={cn("inline-flex items-center gap-2.5", touch && "pl-8")}>{icon}{children}</span>
    </button>
  );
});

export default SlideCommit;
