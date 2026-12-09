/**
 * Card Spotlight (after Aceternity's): a soft JB blue light follows the pointer across a card and its edge catches a
 * little of it. Dark mode only (light mode keeps its outline and resting shadow, no glow); mouse and pen only, so
 * phones never pay for it. Pass the returned props to the card and add the class `jb-spotlight` (CSS in index.css).
 *
 *   const spot = useSpotlight();
 *   <div className="card jb-spotlight ..." {...spot}>
 *
 * Used on the Command Deck headline cards (full view) and the simplified view's number tiles. Reduced motion: the light
 * still sits under the pointer, it just does not fade.
 */
export function useSpotlight() {
  const move = (e) => {
    if (e.pointerType === "touch") return;
    const el = e.currentTarget;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--mx", `${e.clientX - r.left}px`);
    el.style.setProperty("--my", `${e.clientY - r.top}px`);
    el.dataset.lit = "";
  };
  const leave = (e) => { delete e.currentTarget.dataset.lit; };
  return { onPointerMove: move, onPointerLeave: leave };
}
