import { Loader2 } from "lucide-react";

export function Button({ variant = "primary", className = "", busy, children, ...props }) {
  const styles = {
    primary: "bg-jb text-black hover:bg-jb-soft",
    ghost: "bg-white/5 text-white hover:bg-white/10",
    danger: "bg-red-500/15 text-red-300 hover:bg-red-500/25",
  }[variant];
  return (
    <button
      {...props}
      disabled={busy || props.disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
    >
      {busy && <Loader2 size={15} className="animate-spin" />}
      {children}
    </button>
  );
}

export function Input({ label, hint, className = "", ...props }) {
  return (
    <label className={`block ${className}`}>
      {label && <span className="mb-1.5 block text-xs font-medium text-white/60">{label}</span>}
      <input
        {...props}
        className="w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-base text-white outline-none transition placeholder:text-white/30 focus:border-jb sm:text-sm"
      />
      {hint && <span className="mt-1 block text-xs text-white/40">{hint}</span>}
    </label>
  );
}

export function Select({ label, options, className = "", ...props }) {
  return (
    <label className={`block ${className}`}>
      {label && <span className="mb-1.5 block text-xs font-medium text-white/60">{label}</span>}
      <select
        {...props}
        className="w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-base text-white outline-none focus:border-jb sm:text-sm"
      >
        {options.map((o) => (
          <option key={o.value ?? o} value={o.value ?? o}>{o.label ?? o}</option>
        ))}
      </select>
    </label>
  );
}

export function Alert({ kind = "error", children }) {
  if (!children) return null;
  const c = kind === "error" ? "border-red-500/30 bg-red-500/10 text-red-200" : "border-jb/30 bg-jb/10 text-jb-soft";
  return <div role={kind === "error" ? "alert" : "status"} className={`rounded-xl border px-3 py-2 text-sm ${c}`}>{children}</div>;
}

export function Badge({ tone = "neutral", children }) {
  const c = {
    neutral: "bg-white/10 text-white/70",
    blue: "bg-jb/15 text-jb-soft",
    amber: "bg-amber-400/15 text-amber-300",
    red: "bg-red-500/15 text-red-300",
    green: "bg-emerald-500/15 text-emerald-300",
  }[tone];
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${c}`}>{children}</span>;
}

export function PageHeader({ title, sub, actions }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 text-sm text-white/50">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ children }) {
  return <p className="px-4 py-10 text-center text-sm text-white/40">{children}</p>;
}
