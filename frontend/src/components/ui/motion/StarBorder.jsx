/**
 * Star Border (after React Bits' StarBorder): a single star of JB blue light runs round the edge of the one primary call
 * to action on an empty state (and the Install app card), trailing a soft tail. It replaces Aceternity's Moving Border:
 * `MovingBorder` now renders this, so there is one ring in the app.
 *
 *   <StarBorder><Button>New claim</Button></StarBorder>          // wraps a child; the ring sits 2px outside it
 *   <StarBorder as="button" className="px-4 py-2">Install</StarBorder>
 *
 * React Bits paints the star on a canvas; here it is a conic gradient turned by one registered custom property, so the
 * compositor does the work. Light and Off: a still JB blue ring.
 */
import { forwardRef } from "react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const StarBorder = forwardRef(function StarBorder({ as: Tag = "span", radius = "0.85rem", duration = 4, className, style, children, ...rest }, ref) {
  const { reduced } = useEffects();
  return (
    <Tag ref={ref} {...rest} data-star-border={reduced ? "still" : "moving"}
         className={cn("jb-star-border relative inline-flex p-[2px]", reduced && "jb-star-still", className)}
         style={{ borderRadius: radius, "--star-duration": `${duration}s`, ...style }}>
      {children}
    </Tag>
  );
});

export default StarBorder;
