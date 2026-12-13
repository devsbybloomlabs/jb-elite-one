import { cn } from "@/lib/utils";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";

/**
 * The one answer for a row of filter or view choices on a page (status chips, "show on map", credit or debit notes, a
 * page's own views). Same pill as every tab row, scrolls sideways on a phone, announces the choice to screen readers.
 *  - default: toggle buttons with aria-pressed (a filter)
 *  - tabs: role=tablist with aria-selected (views of the page, like the Sign-off Desk's three lists)
 * options: [{ value, label, count?, testid? }]. For a switch of 2 to 4 short options in a card use RubberSegment.
 */
export default function FilterChips({ options, value, onChange, "aria-label": label, tabs = false, className, ...rest }) {
  return (
    <TabRow as="div" plain role={tabs ? "tablist" : "group"} aria-label={label} className={cn("mb-4", className)} {...rest}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={String(o.value)} type="button" data-testid={o.testid} onClick={() => onChange(o.value)}
            {...(tabs ? { role: "tab", "aria-selected": on } : { "aria-pressed": on })}
            className={tabClass(on)}>
            {o.label}
            {o.count != null && <span className={cn("ml-1.5 text-xs tabular-nums", on ? "" : "opacity-70")}>{o.count}</span>}
          </button>
        );
      })}
    </TabRow>
  );
}
