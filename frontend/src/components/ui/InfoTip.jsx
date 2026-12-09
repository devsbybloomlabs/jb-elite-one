/**
 * The "i" next to a number, tile, chart, heading, tab, filter, column or action (P11.1, made descriptive in P14A).
 * The popover has a bold title, what it means, how it is worked out and what to do about it. It opens on hover, on
 * keyboard focus and on a tap. Content comes from the glossary (lib/glossary.js) by label, or from `text`, `how`,
 * `action` and `title` when a page knows better. With no entry and no text it renders nothing, so it is cheap to put
 * on every label.
 */
import { useRef, useState } from "react";
import { Info } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { glossFor } from "@/lib/glossary";
import { cn } from "@/lib/utils";

/** `ariaLabel`: a name for the button that does not repeat the label it sits beside (fields and buttons), so the field or
 * button stays the only control with that name. */
export default function InfoTip({ label, title, text, how, action, className, size = 14, ariaLabel }) {
  const g = text ? { title: title || label, text, how, action } : glossFor(label);
  const [open, setOpen] = useState(false);
  const timer = useRef(null);
  if (!g) return null;
  const shown = title || g.title || label;
  const hover = (v) => { clearTimeout(timer.current); timer.current = setTimeout(() => setOpen(v), v ? 120 : 120); };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" aria-label={ariaLabel || `About ${shown || "this figure"}`} data-infotip="" data-tour="infotip"
                onMouseEnter={() => hover(true)} onMouseLeave={() => hover(false)}
                onFocus={(e) => { if (e.target.matches?.(":focus-visible")) hover(true); }}
                onBlur={() => hover(false)}
                onClick={(e) => e.stopPropagation()}
                className={cn("inline-grid h-5 w-5 shrink-0 place-items-center rounded-full align-middle text-white/40 transition hover:text-white focus-visible:text-white", className)}>
          <Info size={size} aria-hidden />
        </button>
      </PopoverTrigger>
      {/* taste-skill-ignore: floating overlay */}
      <PopoverContent side="top" align="start" onMouseEnter={() => hover(true)} onMouseLeave={() => hover(false)}
                      onOpenAutoFocus={(e) => e.preventDefault()} onClick={(e) => e.stopPropagation()}
                      className="w-[320px] max-w-[calc(100vw-24px)] border-white/10 bg-ink-700 p-3.5 text-[13px] font-normal normal-case leading-snug tracking-normal text-white shadow-2xl">
        {shown && <p className="text-sm font-bold leading-tight">{shown}</p>}
        <p className={shown ? "mt-1.5" : ""}>{g.text}</p>
        {g.how && (
          <p className="mt-2 text-white/65"><span className="block text-[11px] font-semibold uppercase tracking-wide text-white/40">How it is worked out</span>{g.how}</p>
        )}
        {g.action && (
          <p className="mt-2 text-white/65"><span className="block text-[11px] font-semibold uppercase tracking-wide text-white/40">What to do</span>{g.action}</p>
        )}
      </PopoverContent>
    </Popover>
  );
}

/** A label followed by its "i", for headings and figure captions. */
export function WithInfo({ label, children, text, how, action, title, className, size }) {
  return (
    <span className={cn("inline-flex items-center gap-1", className)}>
      {children ?? label}
      <InfoTip label={label} title={title} text={text} how={how} action={action} size={size} />
    </span>
  );
}
