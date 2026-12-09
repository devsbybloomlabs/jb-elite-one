/**
 * Specular Button (after React Bits' SpecularButton), for the glass hero buttons only: Sign in, the welcome's "Let's
 * go", onboarding Next. One per screen at most. A glass pill whose rim catches a highlight that follows the pointer
 * (and rests at the top-left when the pointer is away), like light on a curved edge.
 *
 *   <SpecularButton type="submit" disabled={busy}>Sign in</SpecularButton>
 *
 * React Bits draws the rim on a canvas each frame; here it is one CSS radial gradient masked to the edge, moved by two
 * custom properties, so it costs nothing while still. Mouse and pen only. Light and Off: the plain primary button.
 */
import { forwardRef } from "react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const SpecularButton = forwardRef(function SpecularButton({ children, className, type = "button", onPointerMove, onPointerLeave, ...rest }, ref) {
  const { reduced } = useEffects();
  if (reduced) {
    return (
      <button ref={ref} type={type} {...rest} onPointerMove={onPointerMove} onPointerLeave={onPointerLeave}
              className={cn("inline-flex items-center justify-center gap-2 rounded-2xl bg-jb px-6 py-3 text-[15px] font-semibold text-black transition-colors hover:bg-jb/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb focus-visible:ring-offset-2 disabled:opacity-50", className)}>
        {children}
      </button>
    );
  }
  const move = (e) => {
    onPointerMove?.(e);
    if (e.pointerType === "touch") return;
    const el = e.currentTarget;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--sx", `${e.clientX - r.left}px`);
    el.style.setProperty("--sy", `${e.clientY - r.top}px`);
    el.dataset.lit = "";
  };
  const leave = (e) => { onPointerLeave?.(e); delete e.currentTarget.dataset.lit; };
  return (
    <button ref={ref} type={type} {...rest} onPointerMove={move} onPointerLeave={leave} data-specular=""
            className={cn("jb-specular glass relative isolate inline-flex items-center justify-center gap-2 overflow-hidden rounded-2xl px-6 py-3 text-[15px] font-semibold text-black focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb focus-visible:ring-offset-2 disabled:opacity-50", className)}>
      <span aria-hidden className="pointer-events-none absolute inset-0 -z-10 bg-jb/90" />
      {children}
    </button>
  );
});

export default SpecularButton;
