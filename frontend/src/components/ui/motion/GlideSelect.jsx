/**
 * Glide Select (after React Bits' GlideSelect), the desktop look of short selects (12 options or fewer: filters, status,
 * period, the company picker). The menu pops out of the trigger on glass and one highlight glides between the rows as
 * the pointer or the arrow keys move. `NativeSelect` switches to it by itself on a desktop, so pages need no change;
 * phones keep the native picker (the iOS wheel) and long lists keep the server-search pickers.
 *
 *   <GlideSelect aria-label="Business" value={id} onChange={setId} options={[{ value: "JBE-PH", label: "JB Elite PH" }]} />
 *
 * ARIA combobox pattern: the trigger keeps focus (`aria-activedescendant`), the menu is a `listbox` of `option`s with
 * `data-value`. Keyboard: Enter, Space or the arrows open it; arrows, Home and End move; a letter jumps; Enter picks;
 * Esc and Tab close. React Bits' hugeicons chevron is lucide's. Light and Off: the same menu, no pop and no glide.
 */
import { forwardRef, useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown } from "lucide-react";
import { useEffects } from "@/lib/effects";
import { cn } from "@/lib/utils";

const ROW = 36;
const PAD = 4;
const norm = (o) => (typeof o === "object" && o !== null ? { ...o, value: String(o.value), label: String(o.label ?? o.value) } : { value: String(o), label: String(o) });

const GlideSelect = forwardRef(function GlideSelect({
  options = [], value, onChange, placeholder = "Select", disabled = false, className, menuClassName, id, icon = true,
  "aria-label": ariaLabel, "aria-labelledby": labelledBy, ...rest
}, ref) {
  const items = options.map(norm);
  const current = value === undefined || value === null ? "" : String(value);
  const selected = items.findIndex((it) => it.value === current);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [pos, setPos] = useState(null);
  const trigger = useRef(null);
  const menu = useRef(null);
  const typed = useRef({ text: "", at: 0 });
  const auto = useId().replace(/[^a-zA-Z0-9-]/g, "");
  const listId = `glide-${auto}`;
  const triggerId = id || `glide-trigger-${auto}`;
  const { reduced } = useEffects();

  const measure = useCallback(() => {
    const t = trigger.current;
    if (!t) return;
    const r = t.getBoundingClientRect();
    const height = items.length * ROW + PAD * 2;
    const below = window.innerHeight - r.bottom;
    const up = below < height + 12 && r.top > below;
    setPos({ left: Math.min(r.left, window.innerWidth - Math.max(r.width, 176) - 8), width: Math.max(r.width, 176),
             top: up ? undefined : r.bottom + 6, bottom: up ? window.innerHeight - r.top + 6 : undefined, up });
  }, [items.length]);

  const show = (at = selected >= 0 ? selected : 0) => {
    if (disabled || !items.length) return;
    measure();
    setActive(at);
    setOpen(true);
  };
  const close = useCallback((focus = true) => { setOpen(false); if (focus) trigger.current?.focus(); }, []);
  const pick = (i) => {
    const it = items[i];
    if (!it || it.disabled) return;
    close();
    if (it.value !== current) onChange?.(it.value);
  };

  useLayoutEffect(() => { if (open) measure(); }, [open, measure]);
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!menu.current?.contains(e.target) && !trigger.current?.contains(e.target)) close(false); };
    const onResize = () => measure();
    document.addEventListener("pointerdown", away, true);
    window.addEventListener("resize", onResize);
    window.addEventListener("scroll", onResize, true);
    return () => {
      document.removeEventListener("pointerdown", away, true);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("scroll", onResize, true);
    };
  }, [open, close, measure]);

  const step = (from, dir) => {
    for (let k = 1; k <= items.length; k += 1) {
      const i = (from + dir * k + items.length) % items.length;
      if (!items[i].disabled) return i;
    }
    return from;
  };
  const onKey = (e) => {
    if (disabled) return;
    if (!open) {
      if (["Enter", " ", "ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); show(); }
      return;
    }
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Tab") close(false);
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => step(a, 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => step(a, -1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(step(-1, 1)); }
    else if (e.key === "End") { e.preventDefault(); setActive(step(items.length, -1)); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(active); }
    else if (e.key.length === 1 && /\S/.test(e.key)) {
      const now = Date.now();
      typed.current = { text: (now - typed.current.at < 700 ? typed.current.text : "") + e.key.toLowerCase(), at: now };
      const hit = items.findIndex((it) => !it.disabled && it.label.toLowerCase().startsWith(typed.current.text));
      if (hit >= 0) setActive(hit);
    }
  };

  const label = selected >= 0 ? items[selected].label : placeholder;
  return (
    <>
      <button ref={(el) => { trigger.current = el; if (typeof ref === "function") ref(el); else if (ref) ref.current = el; }}
              type="button" id={triggerId} role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? listId : undefined}
              aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
              aria-label={ariaLabel} aria-labelledby={labelledBy} disabled={disabled} data-glide-select="" data-value={current}
              onClick={() => (open ? close() : show())} onKeyDown={onKey} {...rest}
              className={cn("relative inline-flex min-w-0 cursor-pointer items-center text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-jb disabled:cursor-not-allowed disabled:opacity-50", className)}>
        <span className={cn("min-w-0 truncate", selected < 0 && "text-white/45")}>{label}</span>
        {icon && <ChevronDown aria-hidden strokeWidth={2} className={cn("pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-white/45 transition-transform duration-200", open && "rotate-180")} />}
      </button>
      {open && pos && createPortal(
        <div ref={menu} id={listId} role="listbox" aria-labelledby={labelledBy || triggerId} tabIndex={-1} data-glide-menu=""
             // inside a Radix dialog the body has pointer-events: none; the portal is still inside the dialog's React tree,
             // so a click here does not count as outside it
             style={{ left: pos.left, width: pos.width, top: pos.top, bottom: pos.bottom, transformOrigin: pos.up ? "bottom" : "top", pointerEvents: "auto" }}
             className={cn("glass fixed z-[95] overflow-hidden rounded-2xl p-1 text-white shadow-[0_18px_50px_rgba(0,0,0,0.35)]", !reduced && "jb-glide-pop", menuClassName)}>
          {/* the one highlight that glides between rows */}
          <span aria-hidden className={cn("pointer-events-none absolute inset-x-1 top-1 rounded-xl bg-jb/[0.16]", !reduced && "transition-transform duration-200 [transition-timing-function:cubic-bezier(0.23,1,0.32,1)]")}
                style={{ height: ROW, transform: `translateY(${Math.max(0, active) * ROW}px)`, opacity: active >= 0 ? 1 : 0 }} />
          {items.map((it, i) => (
            <div key={it.value} id={`${listId}-${i}`} role="option" aria-selected={i === selected} aria-disabled={it.disabled || undefined}
                 data-value={it.value} onPointerEnter={() => !it.disabled && setActive(i)} onPointerDown={(e) => e.preventDefault()} onClick={() => pick(i)}
                 className={cn("relative flex cursor-pointer select-none items-center gap-2 truncate rounded-xl px-3 text-[14px]", it.disabled ? "cursor-not-allowed text-white/30" : i === selected ? "font-semibold text-white" : "text-white/80")}
                 style={{ height: ROW }}>
              <span className="min-w-0 flex-1 truncate">{it.label}</span>
              {i === selected && <Check size={14} aria-hidden className="shrink-0 text-jb-soft" />}
            </div>
          ))}
        </div>,
        document.body,
      )}
    </>
  );
});

export default GlideSelect;
