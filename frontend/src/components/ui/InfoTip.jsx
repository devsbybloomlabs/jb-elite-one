/**
 * The "i" next to a number, tile or chart (P11.1). Hover or focus shows the explanation on desktop; a tap opens it on
 * a phone. Text comes from the glossary (lib/glossary.js) by label, or from `text` when a page knows better.
 */
import { useRef, useState } from "react";
import { Info } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { glossFor } from "@/lib/glossary";
import { cn } from "@/lib/utils";

export default function InfoTip({ label, text, how, className, size = 14 }) {
  const g = text ? { text, how } : glossFor(label);
  const [open, setOpen] = useState(false);
  const timer = useRef(null);
  if (!g) return null;
  const hover = (v) => { clearTimeout(timer.current); timer.current = setTimeout(() => setOpen(v), v ? 120 : 80); };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" aria-label={`About ${label || "this figure"}`} data-infotip="" data-tour="infotip"
                onMouseEnter={() => hover(true)} onMouseLeave={() => hover(false)}
                className={cn("inline-grid h-5 w-5 shrink-0 place-items-center rounded-full align-middle text-white/40 transition hover:text-white focus-visible:text-white", className)}>
          <Info size={size} aria-hidden />
        </button>
      </PopoverTrigger>
      {/* taste-skill-ignore: floating overlay */}
      <PopoverContent side="top" align="start" onMouseEnter={() => hover(true)} onMouseLeave={() => hover(false)}
                      onOpenAutoFocus={(e) => e.preventDefault()}
                      className="w-auto max-w-[280px] border-white/10 bg-ink-700 p-3 text-[13px] leading-snug text-white shadow-2xl">
        <p>{g.text}</p>
        {g.how && <p className="mt-1.5 text-white/60">{g.how}</p>}
      </PopoverContent>
    </Popover>
  );
}

/** A label followed by its "i", for headings and figure captions. */
export function WithInfo({ label, children, text, how, className }) {
  return (
    <span className={cn("inline-flex items-center gap-1", className)}>
      {children ?? label}
      <InfoTip label={label} text={text} how={how} />
    </span>
  );
}
