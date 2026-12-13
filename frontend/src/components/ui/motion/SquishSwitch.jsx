/**
 * Squish Switch (after React Bits' SquishSwitch), for every on/off toggle. The thumb squashes as it travels (wider and
 * flatter mid-way, like a drop of liquid), then settles; the track fills with JB blue.
 *
 *   <SquishSwitch checked={on} onCheckedChange={setOn} aria-label="Sounds and haptics" />
 *
 * Same props as the Radix switch it replaces (checked, defaultChecked, onCheckedChange, disabled, id, name, aria-*), the
 * same `role="switch"`, `aria-checked` and `data-state`, so forms, labels and specs keep working. React Bits springs the
 * thumb with `motion/react`; here it is a CSS transition plus one keyframe. Light and Off: a plain switch.
 */
import { forwardRef, useState } from "react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const SquishSwitch = forwardRef(function SquishSwitch(
  { checked, defaultChecked = false, onCheckedChange, onChange, disabled, className, size = "md", ...props }, ref,
) {
  const controlled = checked !== undefined;
  const [inner, setInner] = useState(defaultChecked);
  const on = controlled ? !!checked : inner;
  const [moves, setMoves] = useState(0);  // re-keys the squash so it replays on every toggle
  const { reduced } = useEffects();
  const toggle = () => {
    if (disabled) return;
    if (!controlled) setInner(!on);
    setMoves((m) => m + 1);
    onCheckedChange?.(!on);
    onChange?.(!on);
  };
  const sm = size === "sm";
  return (
    <button ref={ref} type="button" role="switch" aria-checked={on} data-state={on ? "checked" : "unchecked"} disabled={disabled}
            onClick={toggle} {...props}
            className={cn("group/sq relative inline-flex shrink-0 cursor-pointer items-center rounded-full p-[3px] transition-colors duration-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb focus-visible:ring-offset-2 focus-visible:ring-offset-transparent disabled:cursor-not-allowed disabled:opacity-50",
              sm ? "h-5 w-9" : "h-[26px] w-[46px]", on ? "bg-jb" : "bg-white/[0.16] light:bg-black/[0.14]", className)}>
      <span aria-hidden data-squish-thumb
            className={cn("pointer-events-none block rounded-full bg-white shadow-[0_1px_3px_rgba(0,0,0,0.3)] transition-transform duration-300 [transition-timing-function:cubic-bezier(0.34,1.4,0.64,1)] light:bg-ink-950",
              sm ? "h-3.5 w-3.5" : "h-5 w-5", on ? (sm ? "translate-x-4" : "translate-x-5") : "translate-x-0")}>
        {/* the squash rides on an inner span so it never fights the travel transform */}
        <span key={moves} className={cn("block h-full w-full rounded-full bg-white light:bg-ink-950", moves > 0 && !reduced && "jb-squish")} />
      </span>
    </button>
  );
});

export default SquishSwitch;
