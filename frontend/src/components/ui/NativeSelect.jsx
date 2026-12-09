/**
 * The one select look. The browser's own arrow is hidden (it renders differently per OS and sits against the edge); a
 * centred chevron with fixed padding replaces it. variant: "field" (boxed, forms and side lists), "pill" (borderless,
 * inline toolbars) or "compact".
 *
 * P21 H1: on a desktop (fine pointer) a short list of plain <option>s, 12 or fewer, renders as the Glide Select menu;
 * phones keep the native <select> (the iOS wheel, the Android sheet), and so do long lists, option groups and `multiple`.
 * Pages need no change: the same `value`, `onChange(e)` with `e.target.value`, `id`, `aria-label` and `disabled` work on
 * both. E2E specs choose with `pick()` (e2e/support/helpers.js), which handles either.
 */
import { Children, forwardRef, isValidElement, useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import GlideSelect from "@/components/ui/motion/GlideSelect";
import { cn } from "@/lib/utils";

const VARIANTS = {
  field: "w-full rounded-xl border border-white/10 bg-ink-900 py-2.5 pl-3 pr-10 text-sm text-white focus:border-jb",
  pill: "rounded-full bg-transparent py-1.5 pl-3 pr-8 text-[14px] text-white/75 hover:bg-white/[0.06] [field-sizing:content]",
  compact: "rounded-lg bg-white/[0.06] py-1.5 pl-2.5 pr-8 text-white",
};
export const GLIDE_MAX = 12;

const fine = () => typeof window !== "undefined" && !!window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;
function useDesktop() {
  const [on, setOn] = useState(fine);
  useEffect(() => {
    const m = window.matchMedia?.("(hover: hover) and (pointer: fine)");
    const sync = () => setOn(!!m?.matches);
    m?.addEventListener?.("change", sync);
    return () => m?.removeEventListener?.("change", sync);
  }, []);
  return on;
}

/** The options as plain data, or null when the children are anything but a short list of <option>s. */
function plainOptions(children) {
  const list = Children.toArray(children);
  if (!list.length || list.length > GLIDE_MAX) return null;
  if (!list.every((c) => isValidElement(c) && c.type === "option")) return null;
  return list.map((c) => {
    const text = Children.toArray(c.props.children).join("");
    return { value: String(c.props.value ?? text), label: text, disabled: !!c.props.disabled };
  });
}

const NativeSelect = forwardRef(function NativeSelect({ variant = "field", className, wrapClassName, children, ...props }, ref) {
  const desktop = useDesktop();
  const options = desktop && !props.multiple && !props.size ? plainOptions(children) : null;
  if (options) {
    const { value, defaultValue, onChange, name, required, ...rest } = props;  // eslint-disable-line no-unused-vars
    return (
      <span className={cn("relative inline-flex min-w-0 items-center", variant === "field" && "w-full", wrapClassName)}>
        <GlideSelect ref={ref} {...rest} options={options} value={value ?? defaultValue ?? ""}
          onChange={(v) => onChange?.({ target: { value: v, name }, currentTarget: { value: v, name } })}
          className={cn("leading-5", VARIANTS[variant], variant !== "field" && "[&>svg]:right-2.5", className)} />
      </span>
    );
  }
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
