// Small shared pieces for the customer portal (CSX-01..05): data hook on portalApi, session context, list rows.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { errorText, portalApi } from "@/lib/api";
import { Alert, Badge } from "@/components/ui";
import { cn } from "@/lib/utils";
import { SkeletonRows } from "@/components/ui/Skeleton";

export const PortalCtx = createContext(null);
export const usePortal = () => useContext(PortalCtx);

/** GET on /api/portal; returns { data, error, loading, reload }. Only the latest request may set state. */
export function usePortalApi(path, params) {
  const key = JSON.stringify(params || {});
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const latest = useRef(0);
  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    if (!path) { setState({ data: null, error: null, loading: false }); return; }
    setState((s) => ({ ...s, loading: true }));
    try {
      const r = await portalApi.get(path, { params: JSON.parse(key) });
      if (ticket === latest.current) setState({ data: r.data, error: null, loading: false });
    } catch (e) {
      if (ticket === latest.current) setState({ data: null, error: errorText(e), loading: false });
    }
  }, [path, key]);
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

export const fmtDate = (v) => {
  if (!v) return "";
  const d = new Date(String(v).length <= 10 ? `${v}T00:00:00` : v);
  return Number.isNaN(d.getTime()) ? String(v) : new Intl.DateTimeFormat("en-PH", { dateStyle: "medium" }).format(d);
};

const TONE = {
  delivered: "green", closed: "neutral", shipped: "blue", partially_shipped: "blue", ready: "blue", in_transit: "blue",
  out_for_delivery: "blue", awaiting_stock: "amber", booked: "neutral", sent: "blue", accepted: "green", lost: "neutral",
  expired: "neutral", open: "blue", triaged: "blue", assigned: "blue", in_progress: "blue", on_hold: "amber",
  resolved: "green", cancelled: "neutral", high: "red", normal: "neutral", ok: "green", at_risk: "amber", breached: "red",
  Received: "blue", Quoted: "amber", Ordered: "green", Closed: "neutral", pending: "amber", approved: "green",
  rejected: "red", low: "neutral", medium: "amber", active: "green", inactive: "neutral", invited: "amber",
};
const LABEL = { lost: "closed",  /* FLOW3-8: staff closed it (the reason stays private); customers cannot decline in the portal */
   at_risk: "at risk", breached: "overdue", ok: "on time" };

export function Pill({ value, children }) {
  return <Badge tone={TONE[value] || "neutral"}>{children || LABEL[value] || String(value || "").replace(/_/g, " ")}</Badge>;
}

export function Header({ title, sub, actions }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-bold tracking-tight text-white">{title}</h1>
        {sub && <p className="mt-1 text-sm text-white/65">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

/** A list of tappable rows that reads well from 390 px up (no wide tables in the portal). */
export function RowList({ items, loading, error, empty, label, render, to }) {
  if (error) return <Alert>{error}</Alert>;
  if (loading && !items) return <SkeletonRows rows={3} />;
  if (!items?.length) return <p className="card px-4 py-10 text-center text-sm text-white/60">{empty}</p>;
  return (
    <ul aria-label={label} className="card divide-y divide-white/[0.06]">
      {items.map((it) => (
        <li key={it.id}>
          {to ? (
            <Link to={to(it)} className="flex items-center gap-3 px-4 py-3.5 transition hover:bg-white/[0.04] focus-visible:bg-white/[0.06] focus-visible:outline-none">
              <div className="min-w-0 flex-1">{render(it)}</div>
              <ChevronRight size={16} className="shrink-0 text-white/40" aria-hidden="true" />
            </Link>
          ) : <div className="px-4 py-3.5">{render(it)}</div>}
        </li>
      ))}
    </ul>
  );
}

export function Pager({ total, skip, limit, onChange }) {
  if (!total || total <= limit) return null;
  return (
    <nav aria-label="Pages" className="mt-3 flex items-center justify-between text-sm text-white/65">
      <span>{skip + 1} to {Math.min(skip + limit, total)} of {total}</span>
      <span className="flex gap-2">
        <button type="button" disabled={skip === 0} onClick={() => onChange(Math.max(0, skip - limit))}
                className="rounded-lg px-3 py-1.5 font-semibold hover:bg-white/5 disabled:opacity-40">Previous</button>
        <button type="button" disabled={skip + limit >= total} onClick={() => onChange(skip + limit)}
                className="rounded-lg px-3 py-1.5 font-semibold hover:bg-white/5 disabled:opacity-40">Next</button>
      </span>
    </nav>
  );
}

export function Facts({ items, className }) {
  return (
    <dl className={cn("grid grid-cols-2 gap-x-5 gap-y-3 text-sm sm:grid-cols-3", className)}>
      {items.filter(Boolean).map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="text-xs text-white/60">{k}</dt>
          <dd className="mt-0.5 break-words text-white/90">{v || "-"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Panel({ title, children, actions, className }) {
  return (
    <section className={cn("card p-4 sm:p-5", className)}>
      {(title || actions) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-base font-semibold text-white">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function BackLink({ to, children }) {
  return <Link to={to} className="hit-44 mb-3 inline-block text-sm font-semibold text-jb-soft hover:text-white">{children}</Link>;
}

export function TextArea({ label, id, rows = 4, ...props }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-xs font-medium text-white/70">{label}</label>
      <textarea id={id} rows={rows} {...props}
        className="w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-sm text-white placeholder:text-white/40 focus-visible:border-jb focus-visible:outline-none" />
    </div>
  );
}

export function PortalNotFound() {
  return (
    <div className="rounded-2xl bg-ink-800 p-6 text-sm text-white/80" role="status" data-testid="portal-not-found">
      <p className="font-semibold text-white">This page doesn't exist.</p>
      <p className="mt-1 text-white/65">The link may be old. Go back to <Link to="/portal" className="text-jb-soft hover:underline">your portal</Link>.</p>
    </div>
  );
}
