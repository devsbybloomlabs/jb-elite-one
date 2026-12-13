/** Shared pieces for the service pages (P6): priorities, SLA chip, customer + machine pickers, small formatters. */
import { useEffect, useState } from "react";
import { Clock } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Badge } from "@/components/ui";
import { cn } from "@/lib/utils";
import InfoTip from "@/components/ui/InfoTip";
import { fmtDateOrDash, localToday } from "@/lib/format";
export const PRIORITIES = ["low", "normal", "high", "critical"];
export const PRIORITY_OPTIONS = PRIORITIES.map((p) => ({ value: p, label: p[0].toUpperCase() + p.slice(1) }));
export const STATUSES = ["open", "triaged", "assigned", "in_progress", "on_hold", "resolved", "closed", "cancelled"];
export const OPEN_STATUSES = ["open", "triaged", "assigned", "in_progress", "on_hold"];
/** Mirrors backend modules/service/common.py TRANSITIONS (status -> statuses it may move to by hand). */
export const TRANSITIONS = {
  open: ["triaged", "assigned", "cancelled"],
  triaged: ["assigned", "cancelled", "on_hold"],
  assigned: ["in_progress", "on_hold", "cancelled", "triaged"],
  in_progress: ["on_hold", "resolved"],
  on_hold: ["assigned", "in_progress", "cancelled"],
  resolved: ["closed", "in_progress"],
  closed: ["in_progress"],
  cancelled: [],
};
export const WO_STATUSES = ["scheduled", "en_route", "on_site", "completed", "cancelled"];
export const WO_OPEN = ["scheduled", "en_route", "on_site"];
// OPS-23: work order types as words
export const WO_TYPES = { repair: "Repair", pm: "Preventive maintenance", install: "Installation" };
export const woType = (t) => WO_TYPES[t] || (t ? t.charAt(0).toUpperCase() + t.slice(1).replace(/_/g, " ") : "");

/** Service managers see every ticket and job in their companies; engineers only their own. The server decides who is
 *  a manager (`/auth/me` service_manager, the same rule its lists filter by), so screens and data never disagree. */
export function useIsManager() {
  const { user, can } = useAuth();
  return user?.service_manager ?? can("service", "approve");
}

const PRIORITY_TONE = { low: "neutral", normal: "neutral", high: "amber", critical: "red" };
export function Priority({ value }) {
  return <Badge tone={PRIORITY_TONE[value] || "neutral"}>{value || "normal"}</Badge>;
}

export const fmtMinutes = (m) => {
  if (m == null || Number.isNaN(m)) return "-";
  const a = Math.abs(Math.round(m));
  if (a < 60) return `${a}m`;
  if (a < 60 * 48) return `${Math.floor(a / 60)}h ${a % 60 ? `${a % 60}m` : ""}`.trim();
  return `${Math.round(a / 1440)}d`;
};
export const num = (v, d = 1) => (v == null ? "-" : Number(v).toFixed(d).replace(/\.0+$/, ""));
export const pct = (v) => (v == null ? "-" : `${num(v)}%`);
/** The day of a timestamp (string) in the company zone; a Date built by a week grid (local midnight) keeps its own calendar day. */
export const isoDay = (d) => {
  if (typeof d === "string") return localToday(new Date(d));
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
/** "2026-12-05" -> "Dec 5, 2026", "-" when empty (the one date-only formatter, lib/format). */
export const fmtDay = fmtDateOrDash;
export const dayCount = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
export const localInput = (d) => {
  const off = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - off).toISOString().slice(0, 16);
};

/** SLA state from the ticket: prefers the server's `sla_state`, else computes from the due dates. */
export function slaOf(t) {
  if (!t) return null;
  if (!OPEN_STATUSES.includes(t.status)) return null;
  const s = t.sla_state;
  if (s && typeof s === "object") return { state: s.state, minutes: s.minutes_left, label: s.label };
  if (typeof s === "string") return { state: s, minutes: t.minutes_left };
  const due = t.first_response_at ? t.sla?.resolution_due_at : (t.sla?.response_due_at || t.sla?.resolution_due_at);
  if (!due) return null;
  const mins = (new Date(due).getTime() - Date.now()) / 60000;
  const state = mins < 0 ? "breached" : mins < 120 ? "at_risk" : "ok";
  return { state, minutes: mins };
}

/** SVC-08 countdown chip. */
export function SlaChip({ ticket, className }) {
  const [, tick] = useState(0);
  useEffect(() => { const i = setInterval(() => tick((n) => n + 1), 60000); return () => clearInterval(i); }, []);
  const s = slaOf(ticket);
  if (!s) return null;
  const tone = s.state === "breached" ? "bg-red-500/15 text-red-300" : s.state === "at_risk" ? "bg-amber-400/15 text-amber-300" : "bg-emerald-500/15 text-emerald-300";
  const text = s.state === "breached"
    ? `SLA breached${s.minutes != null ? ` ${fmtMinutes(s.minutes)} ago` : ""}`
    : `SLA ${s.minutes != null ? `${fmtMinutes(s.minutes)} left` : s.state.replace("_", " ")}`;
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold", tone, className)}>
      <Clock size={11} aria-hidden /> {text}
    </span>
  );
}

export function Stat({ label, value, note, tone }) {
  return (
    <div className="min-w-0">
      <p className={cn("break-words text-xl font-bold tracking-tight tabular-nums sm:text-2xl",
        tone === "red" ? "text-red-300" : tone === "blue" ? "text-jb-soft" : tone === "amber" ? "text-amber-300" : "text-white")}>{value}</p>
      <p className="mt-1 flex items-center gap-1 text-sm text-white/70">{label}<InfoTip label={label} size={12} /></p>
      {note && <p className="text-xs text-white/55">{note}</p>}
    </div>
  );
}

export function Stats({ label, children }) {
  return <section aria-label={label} className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:p-6 lg:grid-cols-3 xl:grid-cols-6">{children}</section>;
}

export const NATIVE_SELECT = "rounded-xl border border-white/10 bg-ink-900 px-2 py-2 text-sm text-white focus:border-jb focus:outline-none";

/** Lists come back as an array or `{items}`; accept both. */
export const listOf = (d) => (Array.isArray(d) ? d : d?.items || []);
