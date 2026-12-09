/**
 * Spotlight Card (after React Bits' SpotlightCard), for first-screen cards, integration cards and report cards: a soft
 * JB blue light follows the pointer across the card and its edge catches a little of it. It wraps the existing
 * `useSpotlight` hook and `.jb-spotlight` CSS (components/ui/motion/Spotlight.js, index.css), so there is one spotlight.
 *
 *   <SpotlightCard as="section" className="card p-5">...</SpotlightCard>
 *
 * Desktop mouse and pen only (touch never lights it); dark mode only, like the hook. Light and Off: no light, just the
 * card.
 */
import { forwardRef } from "react";
import { useSpotlight } from "@/components/ui/motion/Spotlight";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const SpotlightCard = forwardRef(function SpotlightCard({ as: Tag = "div", className, children, ...rest }, ref) {
  const { reduced } = useEffects();
  const spot = useSpotlight();
  return (
    <Tag ref={ref} {...rest} {...(reduced ? {} : spot)} data-spotlight={reduced ? undefined : ""}
         className={cn(!reduced && "jb-spotlight", className)}>
      {children}
    </Tag>
  );
});

export default SpotlightCard;
