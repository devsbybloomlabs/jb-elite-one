/**
 * App-level UI kit. Thin wrappers over shadcn/ui (components/ui/shadcn) that keep the
 * props pages already use: Button variant primary|ghost|danger + busy, Input/Select
 * with label + hint, Badge tone, Alert kind.
 */
import { useId } from "react";
import { Loader2 } from "lucide-react";
import { Button as UiButton } from "@/components/ui/shadcn/button";
import { Input as UiInput } from "@/components/ui/shadcn/input";
import { Label } from "@/components/ui/shadcn/label";
import { Badge as UiBadge } from "@/components/ui/shadcn/badge";
import { Alert as UiAlert, AlertDescription } from "@/components/ui/shadcn/alert";
import {
  Select as UiSelect, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/shadcn/select";
import { cn } from "@/lib/utils";
import InfoTip from "@/components/ui/InfoTip";

const BUTTON_VARIANT = {
  primary: { variant: "default", className: "bg-jb text-black hover:bg-jb-soft" },
  ghost: { variant: "secondary", className: "bg-white/5 text-white hover:bg-white/10 light:border light:border-[#ced0d4] light:bg-ink-800 light:hover:bg-ink-700" },
  danger: { variant: "destructive", className: "bg-red-500/15 text-red-300 hover:bg-red-500/25" },
};

/** `info`: an explanation shown by an "i" after the button, for the key actions ({ text, how, action } or a glossary label).
 *  `state` (opt-in, the Stateful Button): "busy" fades the label and spins in its place, "done" draws a tick there. The
 *  label stays in the DOM (only faded), so the button keeps its width and its accessible name. See motion/StatefulButton. */
export function Button({ variant = "primary", className = "", busy, state, children, info, ...props }) {
  const v = BUTTON_VARIANT[variant] || BUTTON_VARIANT.primary;
  const staged = state === "busy" || state === "done";
  const btn = (
    <UiButton
      {...props}
      variant={v.variant}
      disabled={busy || staged || props.disabled}
      aria-busy={busy || state === "busy" || undefined}
      data-state-btn={state || undefined}
      className={cn("h-auto rounded-xl px-4 py-2 font-semibold shadow-none transition active:scale-[0.97]", staged && "relative disabled:opacity-100", info && "pr-9", v.className, className)}
    >
      {busy && !staged && <Loader2 className="animate-spin" />}
      {staged ? (
        <>
          <span className="jb-state-label inline-flex items-center gap-2 opacity-0">{children}</span>
          <span aria-hidden="true" className="absolute inset-0 flex items-center justify-center">
            {state === "busy" ? <Loader2 className="animate-spin" /> : <StateTick />}
          </span>
          {state === "done" && <span className="sr-only" role="status">Done</span>}
        </>
      ) : children}
    </UiButton>
  );
  if (!info) return btn;
  const tip = typeof info === "string" ? { label: info } : info;
  // The "i" sits inside the button's right padding, so it reads as part of the button instead of a stray icon beside it.
  const tone = variant === "primary" ? "!text-black/50 hover:!text-black" : variant === "danger" ? "!text-red-300/60 hover:!text-red-200" : "";
  return (
    <span className="relative inline-flex items-center">
      {btn}
      <InfoTip size={13} ariaLabel="More about this action" {...tip} className={cn("absolute right-2 top-1/2 -translate-y-1/2", tone)} />
    </span>
  );
}

/** The success tick of the Stateful Button: the stroke draws in (CSS .jb-tick in index.css; still under reduced motion). */
export function StateTick({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className="jb-tick">
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}

/** Fixed-width fields (w-64) fill the row on a phone, so filter bars stop looking ragged. `shrink-0` opts out. */
const phoneFull = (c) => (c && !/\bshrink-0\b/.test(c) ? c.replace(/(^|\s)(w-\d+)(?=\s|$)/g, "$1max-sm:w-full $2") : c);

export function Field({ id, label, hint, className, children }) {
  return (
    <div className={cn("block", phoneFull(className))}>
      {label && (
        <div className="mb-1.5 flex items-center gap-1">
          <Label htmlFor={id} className="block text-xs font-medium text-white/60">{label}</Label>
          {/* beside the label, not inside it, so the control's accessible name stays the plain label */}
          {typeof label === "string" && <InfoTip label={label} size={12} className="h-4 w-4" ariaLabel="More about this field" />}
        </div>
      )}
      {children}
      {hint && <span id={`${id}-hint`} className="mt-1 block text-xs text-white/40">{hint}</span>}
    </div>
  );
}

export function Input({ label, hint, className = "", id, ...props }) {
  const auto = useId();
  const fid = id || auto;
  return (
    <Field id={fid} label={label} hint={hint} className={className}>
      <UiInput
        id={fid}
        aria-describedby={hint ? `${fid}-hint` : undefined}
        {...props}
        className="h-auto rounded-xl border-white/10 bg-ink-900 px-3 py-2.5 text-white placeholder:text-white/30 focus-visible:border-jb"
      />
    </Field>
  );
}

/** A multi-line field styled like Input, for notes and messages. */
export function Textarea({ label, hint, className = "", id, rows = 3, ...props }) {
  const auto = useId();
  const fid = id || auto;
  return (
    <Field id={fid} label={label} hint={hint} className={className}>
      <textarea
        id={fid}
        rows={rows}
        aria-describedby={hint ? `${fid}-hint` : undefined}
        {...props}
        className="block w-full resize-y rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-base text-white placeholder:text-white/30 focus-visible:border-jb focus-visible:outline-none md:text-sm"
      />
    </Field>
  );
}

// Radix Select can't hold an empty-string value, so "" round-trips through a sentinel.
const EMPTY = "__empty__";

/** options: ["A", "B"] or [{ value, label }]. onChange receives { target: { value } } like a native select. */
export function Select({ label, options, className = "", value, onChange, disabled, id, placeholder, "aria-label": ariaLabel }) {
  const auto = useId();
  const fid = id || auto;
  const opts = options.map((o) => (typeof o === "object" ? o : { value: o, label: o }));
  return (
    <Field id={fid} label={label} className={className}>
      <UiSelect
        value={value === "" || value == null ? (placeholder && !opts.some((o) => o.value === "") ? "" : EMPTY) : String(value)}
        onValueChange={(v) => onChange?.({ target: { value: v === EMPTY ? "" : v } })}
        disabled={disabled}
      >
        <SelectTrigger id={fid} aria-label={label ? undefined : ariaLabel} className="h-auto rounded-xl border-white/10 bg-ink-900 px-3 py-2.5 text-white focus:ring-jb">
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent>
          {opts.map((o) => (
            <SelectItem key={String(o.value)} value={o.value === "" ? EMPTY : String(o.value)}>{o.label}</SelectItem>
          ))}
        </SelectContent>
      </UiSelect>
    </Field>
  );
}

/** kind: "error" (default), "warning" or "info". */
export function Alert({ kind = "error", children, action }) {
  if (!children) return null;
  const c = kind === "error" ? "border-red-500/30 bg-red-500/10 text-red-200"
    : kind === "warning" ? "border-amber-400/30 bg-amber-400/10 text-amber-200" : "border-jb/30 bg-jb/10 text-jb-soft";
  return (
    <UiAlert role={kind === "error" ? "alert" : "status"} className={cn("rounded-xl px-3 py-2", c)}>
      <AlertDescription className="text-sm">{children}</AlertDescription>
      {action && <div className="mt-1.5">{action}</div>}
    </UiAlert>
  );
}

const TONE = {
  neutral: "bg-white/10 text-white/70",
  blue: "bg-jb/15 text-jb-soft",
  amber: "bg-amber-400/15 text-amber-300",
  red: "bg-red-500/15 text-red-300",
  green: "bg-emerald-500/15 text-emerald-300",
};

export function Badge({ tone = "neutral", children }) {
  return (
    <UiBadge variant="outline" className={cn("shrink-0 whitespace-nowrap rounded-full border-transparent px-2 py-0.5 text-[11px] font-semibold", TONE[tone])}>
      {/* status values arrive lowercase ("on site"); show them in sentence case without changing the text itself */}
      <span className="inline-block first-letter:uppercase">{children}</span>
    </UiBadge>
  );
}

export function PageHeader({ title, sub, actions, plain, info }) {
  const tip = typeof info === "object" && info ? info : { label: typeof info === "string" ? info : title };
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <div className="flex items-center gap-1.5">
          <h1 className="text-2xl font-bold tracking-tight">
            {title}
            {plain && <span className="ml-2 align-middle text-[11px] font-medium tracking-normal text-white/40" title={`Also called ${plain}`}>{plain}</span>}
          </h1>
          {info !== false && typeof (tip.label ?? title) === "string" && <InfoTip size={16} {...tip} />}
        </div>
        {sub && <p className="mt-1 text-sm text-white/50">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ children }) {
  return <p className="px-4 py-10 text-center text-sm text-white/40">{children}</p>;
}
