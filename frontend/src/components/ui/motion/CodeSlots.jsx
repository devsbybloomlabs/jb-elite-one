/**
 * Code Slots (after React Bits'), for the 6-digit MFA code: six boxes, each digit pops into its box and the next box
 * glows where the caret is. Underneath it is one real <input> (transparent, laid over the boxes), so the label, paste,
 * the phone's one-time-code autofill, password managers and tests that fill the field all work as before.
 *
 *   <CodeSlots label="Code" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} autoFocus />
 *
 * Reduced motion: digits appear without the pop and the caret does not blink.
 */
import { useId, useState } from "react";
import { Label } from "@/components/ui/shadcn/label";
import { cn } from "@/lib/utils";

export default function CodeSlots({ label, value = "", onChange, length = 6, id, className, hint, ...props }) {
  const auto = useId();
  const fid = id || auto;
  const [focused, setFocused] = useState(false);
  const digits = String(value).slice(0, length).split("");
  const at = Math.min(digits.length, length - 1);
  return (
    <div className={cn("block", className)}>
      {label && <Label htmlFor={fid} className="mb-1.5 block text-xs font-medium text-white/60">{label}</Label>}
      <div className="relative">
        <div aria-hidden className="grid grid-cols-6 gap-2">
          {Array.from({ length }, (_, i) => (
            <span key={i}
              className={cn("relative grid h-12 place-items-center rounded-xl border bg-ink-900 text-xl font-bold tabular-nums text-white transition-colors",
                focused && i === at && digits.length < length ? "border-jb ring-2 ring-jb/30" : "border-white/10")}>
              {digits[i] ? <span key={`${i}-${digits[i]}`} className="jb-slot-in">{digits[i]}</span>
                : focused && i === at ? <span className="jb-caret h-5 w-0.5 rounded bg-jb" /> : null}
            </span>
          ))}
        </div>
        <input id={fid} value={value} onChange={onChange} maxLength={length} inputMode="numeric" autoComplete="one-time-code"
          pattern={`[0-9]{${length}}`} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
          aria-describedby={hint ? `${fid}-hint` : undefined}
          className="absolute inset-0 h-full w-full cursor-text rounded-xl bg-transparent text-base text-transparent caret-transparent opacity-[0.01] outline-none [letter-spacing:2.5em]"
          {...props} />
      </div>
      {hint && <span id={`${fid}-hint`} className="mt-1 block text-xs text-white/40">{hint}</span>}
    </div>
  );
}
