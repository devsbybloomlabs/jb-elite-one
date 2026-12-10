/**
 * Rubber Segment (after React Bits' RubberSegment), for every 2 to 4 option toggle: theme, Motion and effects, the menu,
 * day/week/month periods, Simplified/Full. A radio group whose thumb stretches like rubber when it moves: the leading
 * edge goes first and the trailing edge catches up, then it settles.
 *
 *   <RubberSegment aria-label="Theme" value={pref} onChange={setPref}
 *                  items={[{ value: "light", label: "Light", icon: Sun }, ...]} />
 *
 * React Bits drives the edges with `motion/react` springs; here they are two CSS transitions (left and right) with
 * different timings, so `motion` stays out of the main bundle. Keyboard: arrows (and Home, End) move and choose, like
 * native radios; one tab stop. Light and Off: the thumb jumps. In the light theme the thumb is the white panel colour
 * (`bg-panel`; `bg-white` is the foreground there, which drew a black thumb over dark text before P21 H2).
 *
 * `pressed`: a row of toggle buttons instead (`role="group"`, each a button with `aria-pressed`), for rows that were
 * pressed-button groups before and that people and specs find as buttons (Command Deck Simplified/Full, the feed
 * filter). The arrows still move; every button is a tab stop. `fit`: each option as wide as its words (long labels, a
 * row that scrolls on phones) instead of equal widths.
 */
import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const EASE = "cubic-bezier(0.23, 1, 0.32, 1)";
const LEAD_MS = 260;
const TRAIL_MS = 420;

export default function RubberSegment({ items, value, onChange, className, size = "md", disabled = false, pressed = false, fit = false, "aria-label": label, name, ...rest }) {
  const list = items.map((it) => (typeof it === "string" ? { value: it, label: it } : it));
  const index = Math.max(0, list.findIndex((it) => it.value === value));
  const { reduced } = useEffects();
  const track = useRef(null);
  const thumb = useRef(null);
  const buttons = useRef([]);
  const last = useRef(null);
  const [ready, setReady] = useState(false);

  const place = useCallback((animate) => {
    const t = track.current, th = thumb.current, b = buttons.current[index];
    if (!t || !th || !b) return;
    const left = b.offsetLeft;
    const right = t.clientWidth - (b.offsetLeft + b.offsetWidth);
    const prev = last.current;
    if (animate && prev && !reduced) {
      const goingRight = left > prev.left;
      // the edge in the direction of travel leads, the other trails: the thumb stretches, then settles
      th.style.transition = goingRight
        ? `right ${LEAD_MS}ms ${EASE}, left ${TRAIL_MS}ms ${EASE}`
        : `left ${LEAD_MS}ms ${EASE}, right ${TRAIL_MS}ms ${EASE}`;
    } else th.style.transition = "none";
    th.style.left = `${left}px`;
    th.style.right = `${right}px`;
    last.current = { left, right };
  }, [index, reduced]);

  useLayoutEffect(() => { place(ready); setReady(true); }, [place]);  // eslint-disable-line react-hooks/exhaustive-deps
  useLayoutEffect(() => {
    if (typeof ResizeObserver !== "function" || !track.current) return undefined;
    const ro = new ResizeObserver(() => place(false));
    ro.observe(track.current);
    return () => ro.disconnect();
  }, [place]);

  const choose = (i) => {
    if (disabled || !list[i] || list[i].disabled) return;
    if (list[i].value !== value) onChange?.(list[i].value, i);
  };
  const onKey = (e) => {
    const n = list.length;
    const to = { ArrowRight: index + 1, ArrowDown: index + 1, ArrowLeft: index - 1, ArrowUp: index - 1, Home: 0, End: n - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const i = (to + n) % n;
    choose(i);
    buttons.current[i]?.focus();
  };

  const h = size === "sm" ? "py-1.5 text-[12px]" : size === "lg" ? "py-3 text-[14px]" : "py-2.5 text-[13px]";
  return (
    <div ref={track} role={pressed ? "group" : "radiogroup"} aria-label={label} aria-disabled={disabled || undefined} onKeyDown={onKey}
         className={cn("relative grid grid-flow-col gap-1 rounded-2xl bg-white/[0.045] p-1", fit ? "auto-cols-max" : "auto-cols-fr", disabled && "opacity-50", className)} {...rest}>
      <span ref={thumb} aria-hidden data-rubber-thumb
            className={cn("pointer-events-none absolute inset-y-1 rounded-xl bg-white/[0.14] light:bg-panel light:shadow-[0_1px_3px_rgba(15,23,42,0.18)]", !ready && "opacity-0")} />
      {list.map((it, i) => {
        const on = i === index;
        const Icon = it.icon;
        return (
          <button key={it.value} ref={(el) => { buttons.current[i] = el; }} type="button"
                  {...(pressed ? { "aria-pressed": on } : { role: "radio", "aria-checked": on, tabIndex: on ? 0 : -1 })} disabled={disabled || it.disabled} name={name} data-value={it.value} data-testid={it.testid}
                  onClick={() => choose(i)}
                  className={cn("relative z-[1] flex min-w-0 items-center justify-center gap-1.5 rounded-xl font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb",
                    fit ? "px-3.5" : "px-2", h, on ? "text-white" : "text-white/55 hover:text-white")}>
            {Icon && <Icon size={15} aria-hidden />}<span className="truncate">{it.label}</span>
          </button>
        );
      })}
    </div>
  );
}
