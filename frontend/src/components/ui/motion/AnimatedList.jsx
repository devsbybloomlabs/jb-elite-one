/**
 * Animated List (after React Bits' AnimatedList), for the Alerts page and Notifications popover, the Sign-off Desk queue
 * and the morning brief items. Rows pop in one after another the first time they show, one highlight follows the
 * pointer or the arrow keys, and the scroll box fades at the edge that has more under it.
 *
 *   <AnimatedList aria-label="Alerts" items={items} getKey={(n) => n.id}
 *                 renderItem={(n, i, active) => <Row n={n} />} onItemSelect={(n) => open(n)} />
 *
 * A `listbox` of `option`s (one tab stop; arrows, Home and End move; Enter or a click selects). It joins `useArrivals`
 * (rows that arrive later slide in with `.jb-arrive`), so there is one way to animate a list. React Bits' hugeicons are
 * lucide's. Light and Off: rows just appear.
 */
import { useEffect, useRef, useState } from "react";
import useEdgeFade from "@/components/ui/motion/useEdgeFade";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const STAGGER_MS = 45;

export default function AnimatedList({ items = [], renderItem, onItemSelect, getKey = (it, i) => it?.id ?? i, maxHeight = 440, className, itemClassName, "aria-label": label = "List", ...rest }) {
  const { reduced } = useEffects();
  const [active, setActive] = useState(-1);
  const seen = useRef(new Set());
  const box = useRef(null);
  const fade = useEdgeFade();
  const id = useRef(`al-${Math.random().toString(36).slice(2, 8)}`).current;
  // a row pops in once, the first time it is drawn
  const fresh = items.map((it, i) => !seen.current.has(getKey(it, i)));
  useEffect(() => { items.forEach((it, i) => seen.current.add(getKey(it, i))); });

  useEffect(() => {
    if (active < 0) return;
    box.current?.querySelector(`#${id}-${active}`)?.scrollIntoView?.({ block: "nearest" });
  }, [active, id]);

  const onKey = (e) => {
    const n = items.length;
    if (!n) return;
    const to = { ArrowDown: Math.min(n - 1, active + 1), ArrowUp: Math.max(0, active - 1), Home: 0, End: n - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); setActive(to); return; }
    if ((e.key === "Enter" || e.key === " ") && active >= 0) { e.preventDefault(); onItemSelect?.(items[active], active); }
  };

  let order = 0;
  return (
    <div ref={(el) => { box.current = el; fade(el); }} role="listbox" aria-label={label} tabIndex={0} onKeyDown={onKey}
         aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined} onFocus={() => active < 0 && items.length && setActive(0)}
         style={{ maxHeight }} className={cn("flex flex-col gap-2 overflow-y-auto overscroll-contain rounded-2xl focus:outline-none focus-visible:ring-2 focus-visible:ring-jb", className)} {...rest}>
      {items.map((it, i) => {
        const pop = fresh[i] && !reduced;
        const delay = pop ? order++ * STAGGER_MS : 0;
        return (
          <div key={getKey(it, i)} id={`${id}-${i}`} role="option" aria-selected={i === active}
               onPointerEnter={() => setActive(i)} onClick={() => { setActive(i); onItemSelect?.(it, i); }}
               className={cn("cursor-pointer rounded-xl transition-colors", i === active && "bg-white/[0.06]", pop && "jb-list-pop", itemClassName)}
               style={pop ? { animationDelay: `${Math.min(delay, 600)}ms` } : undefined}>
            {renderItem ? renderItem(it, i, i === active) : String(it)}
          </div>
        );
      })}
    </div>
  );
}
