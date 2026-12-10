/**
 * Animated List (after React Bits' AnimatedList), for the Alerts page and Notifications popover, the Sign-off Desk queue
 * and the morning brief items. Rows pop in one after another the first time they show (and a row that arrives later,
 * live or by "show more", pops in when it does), one highlight follows the pointer or the arrow keys, and the scroll box
 * fades at the edge that has more under it.
 *
 *   <AnimatedList aria-label="Alerts" items={items} getKey={(n) => n.id}
 *                 renderItem={(n, i, active) => <Row n={n} />} onItemSelect={(n) => open(n)} />
 *
 * Two kinds:
 *   - `kind="listbox"` (default): a `listbox` of `option`s (one tab stop; arrows, Home and End move; Enter or a click
 *     selects). For rows that are only text.
 *   - `kind="list"`: a plain `list` of `listitem`s for rows that carry their own button or link (alerts, brief items),
 *     so nothing interactive sits inside an option. Same pop and edge fade, no selection.
 * `useListPop(keys)` is the same pop for rows that are not in this component (the Sign-off Desk table: DataTable
 * `animateRows`). It replaces `useArrivals` on the Alerts page, so a list animates one way. React Bits' hugeicons are
 * lucide's. Light and Off: rows just appear.
 */
import { useEffect, useRef, useState } from "react";
import useEdgeFade from "@/components/ui/motion/useEdgeFade";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const STAGGER_MS = 45;
const MAX_DELAY_MS = 600;
const POP_WINDOW_MS = 1200;  // a re-render inside this window keeps the pop class, so it is never cut short

/**
 * `pop(key)` gives `{ className, style }` for a row drawn for the first time (staggered in the order they arrive), or
 * undefined for a row already seen. Light and Off: always undefined.
 */
export function useListPop(keys) {
  const { reduced } = useEffects();
  const seen = useRef(new Map());   // key -> { at, delay }
  const now = Date.now();
  const fresh = keys.filter((k) => !seen.current.has(k));
  fresh.forEach((k, i) => seen.current.set(k, { at: now, delay: Math.min(i * STAGGER_MS, MAX_DELAY_MS) }));
  return (key) => {
    if (reduced) return undefined;
    const s = seen.current.get(key);
    if (!s || now - s.at > POP_WINDOW_MS) return undefined;
    return { className: "jb-list-pop", style: { animationDelay: `${s.delay}ms` } };
  };
}

export default function AnimatedList({ items = [], renderItem, onItemSelect, getKey = (it, i) => it?.id ?? i, maxHeight = 440, kind = "listbox", className, itemClassName, "aria-label": label = "List", ...rest }) {
  const [active, setActive] = useState(-1);
  const box = useRef(null);
  const fade = useEdgeFade();
  const id = useRef(`al-${Math.random().toString(36).slice(2, 8)}`).current;
  const pop = useListPop(items.map((it, i) => getKey(it, i)));
  const plain = kind === "list";

  useEffect(() => {
    if (active < 0 || plain) return;
    box.current?.querySelector(`#${id}-${active}`)?.scrollIntoView?.({ block: "nearest" });
  }, [active, id, plain]);

  const onKey = (e) => {
    const n = items.length;
    if (!n) return;
    const to = { ArrowDown: Math.min(n - 1, active + 1), ArrowUp: Math.max(0, active - 1), Home: 0, End: n - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); setActive(to); return; }
    if ((e.key === "Enter" || e.key === " ") && active >= 0) { e.preventDefault(); onItemSelect?.(items[active], active); }
  };

  const boxProps = plain
    ? { role: "list" }
    : { role: "listbox", tabIndex: 0, onKeyDown: onKey, "aria-activedescendant": active >= 0 ? `${id}-${active}` : undefined, onFocus: () => active < 0 && items.length && setActive(0) };
  return (
    <div ref={(el) => { box.current = el; fade(maxHeight === "none" ? null : el); }} aria-label={label} {...boxProps}
         style={maxHeight === "none" ? undefined : { maxHeight }}
         className={cn("flex flex-col gap-2", !plain && "rounded-2xl", maxHeight !== "none" && "overflow-y-auto overscroll-contain", !plain && "focus:outline-none focus-visible:ring-2 focus-visible:ring-jb", className)} {...rest}>
      {items.map((it, i) => {
        const key = getKey(it, i);
        const p = pop(key);
        if (plain) {
          return (
            <div key={key} role="listitem" className={cn(p?.className, itemClassName)} style={p?.style}>
              {renderItem ? renderItem(it, i, false) : String(it)}
            </div>
          );
        }
        return (
          <div key={key} id={`${id}-${i}`} role="option" aria-selected={i === active}
               onPointerEnter={() => setActive(i)} onClick={() => { setActive(i); onItemSelect?.(it, i); }}
               className={cn("cursor-pointer rounded-xl transition-colors", i === active && "bg-white/[0.06]", p?.className, itemClassName)}
               style={p?.style}>
            {renderItem ? renderItem(it, i, i === active) : String(it)}
          </div>
        );
      })}
    </div>
  );
}
