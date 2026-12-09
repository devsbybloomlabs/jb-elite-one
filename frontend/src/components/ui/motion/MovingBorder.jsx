/**
 * Moving Border (after Aceternity's): a thin JB blue light runs round the edge of one call to action. Kept for the
 * single primary action of an empty page (nothing there yet, so this is the way in); use it sparingly.
 *
 *   <MovingBorder on={!items.length}><Link ...>New claim</Link></MovingBorder>
 *
 * `on` false renders the child alone. The child keeps its own look; the ring sits 2px outside it. Reduced motion: a
 * still ring in JB blue.
 */
export default function MovingBorder({ on = true, children, radius = "0.85rem" }) {
  if (!on) return children;
  return (
    <span className="jb-moving-border relative inline-flex p-[2px]" style={{ borderRadius: radius }}>
      {children}
    </span>
  );
}
