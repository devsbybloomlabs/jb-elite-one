/**
 * The admin background (P21 H1): Dot grid or Ghost fibers behind every page of the staff shell, for people whose role the
 * rule `appearance_backgrounds` lists (default super_admin) and who picked one in Account > Settings > Appearance.
 * Only on large screens (lg+) and only at Motion and effects Full; the canvases are lazy chunks, capped at 1.5 device
 * pixels, and pause while the tab is hidden or off screen (useCanvasLoop). It sits under the shell (-z-10 inside the
 * shell's isolated stacking context) and never takes a click.
 */
import { Suspense, lazy, useEffect, useState } from "react";
import { useEffects } from "@/lib/effects";
import { useAuth } from "@/lib/auth";

const DotGrid = lazy(() => import("@/components/ui/motion/DotGrid"));
const GhostFibers = lazy(() => import("@/components/ui/motion/GhostFibers"));

const LG = "(min-width: 1024px)";

function useLarge() {
  const [large, setLarge] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(LG).matches);
  useEffect(() => {
    const mq = window.matchMedia?.(LG);
    if (!mq) return undefined;
    const on = () => setLarge(mq.matches);
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  }, []);
  return large;
}

export default function AppBackground() {
  const { level, background } = useEffects();
  const { appearance } = useAuth() || {};
  const large = useLarge();
  if (!appearance?.backgrounds || background === "none" || level !== "full" || !large) return null;
  const Piece = background === "fibers" ? GhostFibers : DotGrid;
  return (
    <div aria-hidden data-app-background={background} className="pointer-events-none fixed inset-0 -z-10">
      <Suspense fallback={null}><Piece className="h-full w-full" /></Suspense>
    </div>
  );
}
