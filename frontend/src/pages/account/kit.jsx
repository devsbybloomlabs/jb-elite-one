/**
 * Settings building blocks (P27, UI3-4): the grouped Section, the Row (icon tile, title, value, optional editor that
 * opens below, optional action at the right) and the Toggle (label, optional icon tile and note, switch). Account
 * Settings and the Linked Microsoft card both use them, so the settings look changes in one place.
 */
import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { Switch } from "@/components/ui/shadcn/switch";

export function Section({ title, note, children }) {
  return (
    <section aria-label={title} className="mb-7">
      <h2 className="mb-2 px-4 text-[13px] font-semibold text-white/50">{title}</h2>
      <div className="flex flex-col gap-px rounded-3xl bg-white/[0.045] p-1.5">{children}</div>
      {note && <p className="mt-2 px-4 text-xs leading-relaxed text-white/40">{note}</p>}
    </section>
  );
}

/** A settings row. With children it is a disclosure: the editor opens below it. */
export function Row({ icon: Icon, title, value, tone, children, defaultOpen = false, onToggle, id, action }) {
  const [open, setOpen] = useState(defaultOpen);
  const expandable = children !== undefined;
  const head = (
    <>
      <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft"><Icon size={18} strokeWidth={2.1} /></span>
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-semibold">{title}</span>
        {value && <span className={`mt-0.5 block text-[13px] ${tone === "good" ? "text-emerald-300" : tone === "warn" ? "text-amber-300" : "text-white/50"}`}>{value}</span>}
      </span>
      {expandable && <ChevronDown size={17} aria-hidden className={`shrink-0 text-white/30 transition-transform duration-300 ${open ? "rotate-180" : ""}`} />}
    </>
  );
  return (
    <div id={id} className="rounded-2xl">
      {expandable ? (
        <button type="button" aria-expanded={open} onClick={() => { setOpen(!open); onToggle?.(!open); }}
                className="flex w-full items-center gap-3.5 rounded-2xl px-3 py-3 text-left transition-colors hover:bg-white/[0.05] active:scale-[0.99]">{head}</button>
      ) : <div className="flex items-center gap-3.5 px-3 py-3">{head}{action}</div>}
      {expandable && (
        <div className={`grid transition-[grid-template-rows] duration-300 ease-out motion-reduce:transition-none ${open ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
          <div className="overflow-hidden">
            <div inert={open ? undefined : true} className="px-3 pb-4 pt-1">{children}</div>
          </div>
        </div>
      )}
    </div>
  );
}

export const Toggle = ({ label, note, icon: Icon, checked, onChange, disabled }) => (
  <label className="flex min-h-[44px] cursor-pointer items-center justify-between gap-4 rounded-xl px-3 py-2 transition-colors hover:bg-white/[0.04]">
    {Icon && <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft"><Icon size={18} strokeWidth={2.1} /></span>}
    <span className="min-w-0 flex-1">
      <span className={note ? "block text-[15px] font-semibold" : "text-[15px]"}>{label}</span>
      {note && <span className="mt-0.5 block text-[13px] text-white/50">{note}</span>}
    </span>
    <Switch checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={label} />
  </label>
);
