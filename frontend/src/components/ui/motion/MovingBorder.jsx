/**
 * Moving Border: the single primary action of an empty page (nothing there yet, so this is the way in). Since P21 H1 it
 * renders React Bits' Star Border (components/ui/motion/StarBorder.jsx), so the app keeps one ring, not two; this name
 * stays for the pages that already use it.
 *
 *   <MovingBorder on={!items.length}><Link ...>New claim</Link></MovingBorder>
 *
 * `on` false renders the child alone. The child keeps its own look; the ring sits 2px outside it. Light and Off: a still
 * ring in JB blue.
 */
import StarBorder from "@/components/ui/motion/StarBorder";

export default function MovingBorder({ on = true, children, radius = "0.85rem" }) {
  if (!on) return children;
  return <StarBorder radius={radius}>{children}</StarBorder>;
}
