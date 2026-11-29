/** Shared pieces for the Finance pages (P4): company picker, periods, figures and money formats. */
import { useEffect } from "react";
import { fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Select } from "@/components/ui";
import { cn } from "@/lib/utils";

export const php = (m) => fmtMoney(m, "PHP").replace(/\.\d\d$/, "");
/** PHP 103.4M / PHP 845K for headline figures; the exact amount goes in the title. */
export const compact = (m) => {
  const v = (m || 0) / 100;
  const a = Math.abs(v);
  const s = a >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : a >= 1e4 ? `${Math.round(v / 1e3)}K` : Math.round(v).toLocaleString();
  return `PHP ${s}`;
};
export const money = (m, c) => fmtMoney(m, c);
export const whole = (m, c) => fmtMoney(m, c).replace(/\.\d\d$/, "");
export const today = () => new Date().toISOString().slice(0, 10);

export function useCompanies() {
  const { data } = useApi("/finance/companies");
  return data?.items || [];
}

/** Company select. `group` adds the consolidated view (PHP at BSP rates). */
export function CompanyPicker({ value, onChange, group, label = "Company", className = "w-56" }) {
  const cos = useCompanies();
  const opts = [
    ...(group && cos.length > 1 ? [{ value: "consolidated", label: "Consolidated (PHP)" }] : []),
    ...cos.map((c) => ({ value: c.id, label: `${c.name} (${c.currency})` })),
  ];
  // a value this user can't see (e.g. "consolidated" for a one-company accountant) falls back to the first option
  const valid = opts.some((o) => o.value === value);
  useEffect(() => { if (opts.length && !valid) onChange(opts[0].value); }, [opts.length, valid]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!opts.length) return null;
  return <Select label={label} className={className} value={value} onChange={(e) => onChange(e.target.value)} options={opts} />;
}

export function periodOptions() {
  const d = new Date();
  const y = d.getFullYear();
  const m = d.getMonth() + 1;
  const q = Math.floor((m - 1) / 3) + 1;
  const prev = m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, "0")}`;
  return [
    { value: `${y}-${String(m).padStart(2, "0")}`, label: "This month" },
    { value: prev, label: "Last month" },
    { value: `${y}-Q${q}`, label: "This quarter" },
    { value: `${y}`, label: "This year" },
    { value: `${y - 1}`, label: "Last year" },
  ];
}

/** A large figure with its name underneath: the overview's main read. */
export function Figure({ label, value, note, tone, title }) {
  return (
    <div className="min-w-0" title={title}>
      <p className={cn("truncate text-3xl font-bold tracking-tight tabular-nums sm:text-4xl",
        tone === "red" ? "text-red-300" : tone === "blue" ? "text-jb-soft" : "text-white")}>{value}</p>
      <p className="mt-1 text-sm text-white/70">{label}</p>
      {note && <p className="text-xs text-white/45">{note}</p>}
    </div>
  );
}

/** Statement row: name on the left, amount on the right; `strong` for subtotals. */
export function Row({ name, amount, strong, indent, muted }) {
  return (
    <div className={cn("flex items-baseline justify-between gap-4 py-1.5 text-sm",
      strong && "mt-1 rounded-lg bg-white/[0.04] px-2 py-2 font-semibold text-white", indent && "pl-4",
      muted ? "text-white/50" : "text-white/85")}>
      <span className="min-w-0 break-words">{name}</span>
      <span className="shrink-0 tabular-nums">{amount}</span>
    </div>
  );
}
