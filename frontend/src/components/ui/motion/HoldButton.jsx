/**
 * Hold to confirm (after React Bits' HoldButton), for the heavy, irreversible steps that already have a confirm sheet:
 * on a touch screen the button fills with JB blue while it is held and fires after HOLD_MS; letting go early drains it
 * back and nothing happens. Keyboard: hold Enter or Space the same way. With a mouse (a desktop dialog is already the
 * confirm step) it is an ordinary click, so nothing changes there.
 *
 *   <HoldButton onConfirm={...} className="...">Mark paid</HoldButton>   // type="submit" + form="id" also works
 *
 * Used on the phone sheets for Mark payroll paid and Mark a BIR form filed, and on JB AI's Confirm card on a phone.
 * Reduced motion: the fill still shows progress (it is the feedback), without the release spring.
 */
import { forwardRef, useEffect, useRef, useState } from "react";
import { haptic } from "@/lib/haptics";
import { cn } from "@/lib/utils";

export const HOLD_MS = 900;
const touchFirst = () => typeof window !== "undefined" && !!window.matchMedia?.("(pointer: coarse)").matches;

const HoldButton = forwardRef(function HoldButton({ onConfirm, onClick, children, className, fillClassName = "bg-white/25", disabled, type = "button", hint = "Hold to confirm", ...props }, ref) {
  const [touch, setTouch] = useState(false);
  useEffect(() => { setTouch(touchFirst()); }, []);
  const btn = useRef(null);
  const fill = useRef(null);
  const timer = useRef(0);
  const holding = useRef(false);
  const fired = useRef(false);

  const fire = () => {
    fired.current = true;
    haptic("success");
    if (onConfirm) onConfirm();
    else if (type === "submit") btn.current?.form?.requestSubmit?.() ?? btn.current?.closest("form")?.requestSubmit();
  };
  const start = () => {
    if (disabled || holding.current) return;
    holding.current = true;
    fired.current = false;
    const f = fill.current;
    if (f) { f.style.transition = `transform ${HOLD_MS}ms linear`; f.style.transform = "scaleX(1)"; }
    timer.current = setTimeout(() => { holding.current = false; fire(); }, HOLD_MS);
  };
  const stop = () => {
    clearTimeout(timer.current);
    holding.current = false;
    const f = fill.current;
    if (f) { f.style.transition = "transform 260ms cubic-bezier(0.32, 0.72, 0, 1)"; f.style.transform = "scaleX(0)"; }
  };
  useEffect(() => () => clearTimeout(timer.current), []);

  if (!touch) {
    return <button ref={ref} type={type} disabled={disabled} onClick={onClick || (onConfirm ? () => onConfirm() : undefined)} className={className} {...props}>{children}</button>;
  }
  return (
    <button {...props} ref={(el) => { btn.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }}
      type="button" disabled={disabled} aria-describedby={undefined} title={hint}
      onPointerDown={(e) => { e.currentTarget.setPointerCapture?.(e.pointerId); start(); }}
      onPointerUp={stop} onPointerCancel={stop} onPointerLeave={stop} onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => { if ((e.key === "Enter" || e.key === " ") && !e.repeat) { e.preventDefault(); start(); } }}
      onKeyUp={(e) => { if (e.key === "Enter" || e.key === " ") stop(); }}
      onClick={(e) => e.preventDefault()}
      className={cn("relative isolate select-none overflow-hidden [-webkit-touch-callout:none] [touch-action:manipulation]", className)}>
      <span ref={fill} aria-hidden className={cn("absolute inset-0 -z-10 origin-left scale-x-0", fillClassName)} />
      {children}
      <span className="sr-only"> ({hint})</span>
    </button>
  );
});

export default HoldButton;
