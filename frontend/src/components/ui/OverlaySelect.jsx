/** An invisible native select laid over a button-like parent (P27, UI3-14): the parent shows the look, this opens the
 *  phone's own picker. One style for the options in both themes (surface colour and text colour from the theme). */
import { forwardRef } from "react";
import { cn } from "@/lib/utils";

const OverlaySelect = forwardRef(function OverlaySelect({ className, children, ...props }, ref) {
  return (
    <select ref={ref} {...props}
      className={cn("absolute inset-0 h-full w-full cursor-pointer appearance-none bg-transparent opacity-0 [&>option]:bg-ink-800 [&>option]:text-white", className)}>
      {children}
    </select>
  );
});

export default OverlaySelect;
