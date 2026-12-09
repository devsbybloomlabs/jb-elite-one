import { forwardRef, useCallback, useLayoutEffect, useRef } from "react";
import { cn } from "@/lib/utils";
import { TAB_ROW } from "@/lib/tabs";

/**
 * The moving part of every tab row:
 *  - one highlight pill that slides to the open tab (the tabs keep their own active class; once the pill has measured,
 *    CSS makes the active tab's own background transparent so the pill is the only highlight),
 *  - a soft fade on whichever edge still has tabs past it (none when everything fits),
 *  - the open tab scrolled into view on mount and whenever it changes.
 * It watches the row's DOM (class, aria-current, aria-selected, data-state), so NavLink, Radix triggers and plain
 * buttons all work without telling it which tab is open. Reduced motion: the pill jumps, no slide (CSS in index.css).
 */
const ACTIVE = ".jb-tab-on, [data-state=active]";
const ACTIVE_ARIA = "[aria-current=page], [aria-selected=true]";

export function useTabSlide() {
  const ref = useRef(null);
  const sync = useCallback((first) => {
    const row = ref.current;
    if (!row) return;
    const pill = row.querySelector(":scope > [data-tab-pill]");
    const tabs = [...row.children].filter((c) => !c.hasAttribute("data-tab-pill"));
    const on = tabs.find((t) => t.matches(ACTIVE)) || tabs.find((t) => t.matches(ACTIVE_ARIA));
    if (pill) {
      if (on && on.offsetWidth) {
        if (first || row.dataset.tabSlide !== "ready") pill.style.transition = "none";
        pill.style.width = `${on.offsetWidth}px`;
        pill.style.height = `${on.offsetHeight}px`;
        pill.style.transform = `translate(${on.offsetLeft}px, ${on.offsetTop}px)`;
        pill.style.opacity = "1";
        if (pill.style.transition === "none") requestAnimationFrame(() => { pill.style.transition = ""; });
        row.dataset.tabSlide = "ready";
      } else {
        pill.style.opacity = "0";
        delete row.dataset.tabSlide;
      }
    }
    // keep the open tab inside the visible part of a row that scrolls sideways
    if (on && row.scrollWidth > row.clientWidth + 1) {
      const left = on.offsetLeft - 24;
      const right = on.offsetLeft + on.offsetWidth + 32 - row.clientWidth;
      if (row.scrollLeft > left) row.scrollTo({ left, behavior: first ? "auto" : "smooth" });
      else if (row.scrollLeft < right) row.scrollTo({ left: right, behavior: first ? "auto" : "smooth" });
    }
    fades(row);
  }, []);

  useLayoutEffect(() => {
    const row = ref.current;
    if (!row) return undefined;
    sync(true);
    let raf = 0;
    const later = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => sync(false)); };
    const mo = new MutationObserver(later);
    mo.observe(row, { subtree: true, childList: true, attributes: true, attributeFilter: ["class", "aria-current", "aria-selected", "data-state"] });
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(later) : null;
    ro?.observe(row);
    const onScroll = () => fades(row);
    row.addEventListener("scroll", onScroll, { passive: true });
    document.fonts?.ready?.then(later);
    return () => { mo.disconnect(); ro?.disconnect(); row.removeEventListener("scroll", onScroll); cancelAnimationFrame(raf); };
  }, [sync]);
  return ref;
}

function fades(row) {
  const can = row.scrollWidth > row.clientWidth + 1;
  const l = can && row.scrollLeft > 2;
  const r = can && row.scrollLeft + row.clientWidth < row.scrollWidth - 2;
  const v = l && r ? "both" : l ? "left" : r ? "right" : "";
  if (v) row.dataset.fade = v; else delete row.dataset.fade;
}

/** The highlight itself. Render it as the first child of a row that uses useTabSlide. */
export function TabPill() {
  return <span data-tab-pill aria-hidden="true" className="jb-tab-pill" />;
}

const mergeRefs = (...refs) => (el) => refs.forEach((r) => { if (typeof r === "function") r(el); else if (r) r.current = el; });

/** A tab row: `as` nav (links) or div (role="tablist" buttons). `plain` drops the TAB_ROW layout for rows that sit
 *  inline with other controls; pass your own className then. */
const TabRow = forwardRef(function TabRow({ as: Tag = "nav", plain, className, children, ...props }, outer) {
  const ref = useTabSlide();
  return (
    <Tag ref={mergeRefs(ref, outer)} data-tab-row="" className={cn(plain ? "-m-0.5 flex gap-1 overflow-x-auto p-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" : TAB_ROW, "relative", className)} {...props}>
      <TabPill />
      {children}
    </Tag>
  );
});

export { mergeRefs };
export default TabRow;
