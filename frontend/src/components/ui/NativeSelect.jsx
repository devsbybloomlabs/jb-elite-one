/**
 * The one native <select> look. The browser's own arrow is hidden (it renders differently per OS and sits against
 * the edge); a centred chevron with fixed padding replaces it. Native keeps the phone picker and keyboard behaviour.
 * variant: "field" (boxed, forms and side lists) or "pill" (borderless, inline toolbars).
 */
import { forwardRef } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

const VARIANTS = {
  field: "w-full rounded-xl border border-white/10 bg-ink-900 py-2.5 pl-3 pr-10 text-sm text-white focus:border-jb",
  pill: "rounded-full bg-transparent py-1.5 pl-3 pr-8 text-[14px] text-white/75 hover:bg-white/[0.06] [field-sizing:content]",
  compact: "rounded-lg bg-white/[0.06] py-1.5 pl-2.5 pr-8 text-white",
};

const NativeSelect = forwardRef(function NativeSelect({ variant = "field", className, wrapClassName, children, ...props }, ref) {
  return (
    <span className={cn("relative inline-flex min-w-0 items-center", variant === "field" && "w-full", wrapClassName)}>
      <select ref={ref} {...props}
        className={cn("min-w-0 cursor-pointer appearance-none truncate leading-5 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-jb disabled:cursor-not-allowed disabled:opacity-50 [&>option]:bg-ink-800 [&>option]:text-white",
          VARIANTS[variant], className)}>
        {children}
      </select>
      <ChevronDown aria-hidden strokeWidth={2}
        className={cn("pointer-events-none absolute top-1/2 h-4 w-4 -translate-y-1/2 text-white/45", variant === "field" ? "right-3.5" : "right-2.5")} />
    </span>
  );
});

export default NativeSelect;
