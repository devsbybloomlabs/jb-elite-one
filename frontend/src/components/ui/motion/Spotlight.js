/**
 * Card Spotlight (after Aceternity's): a soft JB blue light follows the pointer across a card and its edge catches a
 * little of it. Dark mode only (light mode keeps its outline and resting shadow, no glow); mouse and pen only, so
 * phones never pay for it. Pass the returned props to the card and add the class `jb-spotlight` (CSS in index.css).
 *
 *   const spot = useSpotlight();
 *   <div className="card jb-spotlight ..." {...spot}>
 *
 * Used through SpotlightCard and Magic Bento (first-screen cards and figures, Command Deck headline cards, integration
 * and report cards). P21 H2: only at Motion and effects Full; at Light and Off the card never lights.
 */
import { effectsLevel } from "@/lib/effects";

export function useSpotlight() {
  const move = (e) => {
    if (e.pointerType === "touch" || effectsLevel() !== "full") return;
    const el = e.currentTarget;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--mx", `${e.clientX - r.left}px`);
    el.style.setProperty("--my", `${e.clientY - r.top}px`);
    el.dataset.lit = "";
  };
  const leave = (e) => { delete e.currentTarget.dataset.lit; };
  return { onPointerMove: move, onPointerLeave: leave };
}
