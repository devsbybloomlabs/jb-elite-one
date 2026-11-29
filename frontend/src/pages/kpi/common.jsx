/** Shared pieces for the KPI & Commissions pages (P5): the period/company/department filters, figures, meters and
 * the person card set used by both the People drill-down and the self-service "My KPIs". */
import { createContext, useContext, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { fmtMoney } from "@/lib/format";
import { Alert, Select } from "@/components/ui";
import { Card, label as human } from "@/components/biz";
import { cn } from "@/lib/utils";

const whole = {};
/** Whole units, rounded (not truncated): for big dashboard figures. */
export const php = (m, cur = "PHP") => {
  whole[cur] ||= new Intl.NumberFormat("en-US", { style: "currency", currency: cur, currencyDisplay: "code", minimumFractionDigits: 0, maximumFractionDigits: 0 });
  return whole[cur].format((m || 0) / 100);
};
/** Exact to the centavo: commission amounts. */
export const money = (m, c = "PHP") => fmtMoney(m, c);
/** PHP 103.4M / PHP 845K for headline figures; the exact amount goes in the title. */
export const compact = (m, cur = "PHP") => {
  const v = (m || 0) / 100;
  const a = Math.abs(v);
  const s = a >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : a >= 1e4 ? `${Math.round(v / 1e3)}K` : Math.round(v).toLocaleString();
  return `${cur} ${s}`;
};
export const pct = (v) => (v == null ? "-" : `${v}%`);
export const num = (v) => (v == null ? "-" : Number(v).toLocaleString());

const ym = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;

export function periodOptions() {
  const d = new Date();
  const y = d.getFullYear();
  const q = Math.floor(d.getMonth() / 3) + 1;
  const prev = new Date(y, d.getMonth() - 1, 1);
  const lastQ = q === 1 ? `${y - 1}-Q4` : `${y}-Q${q - 1}`;
  return [
    { value: ym(d), label: "This month" },
    { value: ym(prev), label: "Last month" },
    { value: `${y}-Q${q}`, label: "This quarter" },
    { value: lastQ, label: "Last quarter" },
    { value: `${y}`, label: "This year" },
    { value: `${y - 1}`, label: "Last year" },
  ];
}

export const thisMonth = () => ym(new Date());
export const lastMonth = () => { const d = new Date(); return ym(new Date(d.getFullYear(), d.getMonth() - 1, 1)); };

const FilterCtx = createContext(null);

export function FilterProvider({ children }) {
  const [f, setF] = useState({ period: thisMonth(), company_id: "", department: "" });
  return <FilterCtx.Provider value={[f, setF]}>{children}</FilterCtx.Provider>;
}

/** Filters shared by every KPI tab, as API params (empty values dropped). */
export function useFilters() {
  const [f, setF] = useContext(FilterCtx);
  const params = { period: f.period, company_id: f.company_id || undefined, department: f.department || undefined };
  return { f, setF, params };
}

export function Filters({ department = true, company = true, periods }) {
  const { f, setF } = useFilters();
  const { data } = useApi("/kpi/meta");
  const restricted = data?.restricted_to;
  useEffect(() => {
    // a department head only ever sees their own department
    if (restricted?.length === 1 && f.department !== restricted[0]) setF((x) => ({ ...x, department: restricted[0] }));
  }, [restricted]); // eslint-disable-line react-hooks/exhaustive-deps
  const cos = data?.companies || [];
  return (
    <div className="mb-5 grid grid-cols-2 gap-3 sm:flex sm:flex-wrap sm:items-end">
      <Select label="Period" className="col-span-2 sm:w-44" value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })}
        options={periods || periodOptions()} />
      {company && cos.length > 1 && (
        <Select label="Company" className="sm:w-56" value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value })}
          options={[{ value: "", label: "All companies" }, ...cos.map((c) => ({ value: c.id, label: c.name }))]} />
      )}
      {department && data && (
        <Select label="Department" className="sm:w-48" value={f.department} disabled={restricted?.length === 1}
          onChange={(e) => setF({ ...f, department: e.target.value })}
          options={[...(restricted ? [] : [{ value: "", label: "All departments" }]), ...data.departments.map((d) => ({ value: d, label: d }))]} />
      )}
    </div>
  );
}

/** A large figure with its name underneath. */
export function Figure({ label, value, note, tone, title, small }) {
  return (
    <div className="min-w-0" title={title}>
      <p className={cn("font-bold leading-tight tracking-tight tabular-nums",
        small ? "text-xl sm:text-2xl" : "truncate text-[1.65rem] sm:text-4xl",
        tone === "red" ? "text-red-300" : tone === "blue" ? "text-jb-soft" : tone === "green" ? "text-emerald-300" : "text-white")}>{value}</p>
      <p className="mt-1 text-sm text-white/70">{label}</p>
      {note && <p className="text-xs text-white/45">{note}</p>}
    </div>
  );
}

/** Progress against a target; 100% marks the target. */
export function Meter({ value, className }) {
  const v = value == null ? 0 : Math.max(0, Math.min(150, value));
  return (
    <div className={cn("relative h-2 w-full overflow-hidden rounded-full bg-white/[0.07]", className)} aria-hidden>
      <div className={cn("h-full rounded-full", value >= 100 ? "bg-emerald-400" : "bg-jb")} style={{ width: `${(v / 150) * 100}%` }} />
      <div className="absolute inset-y-0 w-px bg-white/40" style={{ left: `${100 / 1.5}%` }} />
    </div>
  );
}

/** Six-month line, no axes: the shape is the point; values are in the title. */
export function Spark({ points, label, suffix = "", money: isMoney }) {
  const vals = points.map((p) => (p.v == null ? null : Number(p.v)));
  const nums = vals.filter((v) => v != null);
  if (!nums.length) return <span className="text-xs text-white/35">No data</span>;
  const max = Math.max(...nums, 1);
  const min = Math.min(...nums, 0);
  const w = 96;
  const h = 26;
  const step = w / Math.max(1, vals.length - 1);
  const xy = vals.map((v, i) => (v == null ? null : [i * step, h - 2 - ((v - min) / (max - min || 1)) * (h - 4)]));
  const path = xy.filter(Boolean).map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const last = xy.filter(Boolean).at(-1);
  const fmt = (v) => (isMoney ? compact(v) : `${v}${suffix}`);
  return (
    <svg width={w} height={h} role="img" aria-label={`${label}: ${points.map((p) => `${p.m} ${p.v == null ? "none" : fmt(p.v)}`).join(", ")}`}>
      <title>{points.map((p) => `${p.m}: ${p.v == null ? "-" : fmt(p.v)}`).join("\n")}</title>
      <path d={path} fill="none" stroke="#1F99DD" strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round" />
      {last && <circle cx={last[0]} cy={last[1]} r="2.5" fill="#1F99DD" />}
    </svg>
  );
}

const METRIC = {
  attendance_rate_pct: ["Attendance", "%"], late_count_max: ["Times late", ""], task_completion_pct: ["Tasks completed", "%"],
  tickets_per_month: ["Tickets handled", ""], response_minutes: ["Avg response", " min"], resolution_hours: ["Avg resolution", " h"],
  visits_per_month: ["Visits", ""], quote_win_rate_pct: ["Quote win rate", "%"],
};
export const metricLabel = (k) => METRIC[k]?.[0] || human(k);

export function Checks({ checks }) {
  return (
    <ul className="divide-y divide-white/[0.05]">
      {checks.map((c) => {
        const [name, unit] = METRIC[c.metric] || [human(c.metric), ""];
        const lower = ["late_count_max", "response_minutes", "resolution_hours"].includes(c.metric);
        return (
          <li key={c.metric} className="flex items-baseline justify-between gap-3 py-2 text-sm">
            <span className="min-w-0 text-white/80">{name}</span>
            <span className="shrink-0 tabular-nums">
              <span className={cn("font-semibold", c.met === true ? "text-emerald-300" : c.met === false ? "text-amber-300" : "text-white/40")}>
                {c.actual == null ? "no data" : `${c.actual}${unit}`}
              </span>
              <span className="text-white/40"> / {lower ? "max " : ""}{c.target}{unit}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** The KPI card set for one person (KPI-01 individual dashboard, KPI-06 trend). */
export function PersonKpis({ data, commissionLink }) {
  if (!data) return null;
  const s = data.sales;
  const e = data.engineer;
  const a = data.attendance;
  const t = data.tasks;
  const trend = data.trend || [];
  // earned = approved runs only; drafts and submitted runs are shown apart as awaiting approval
  const earned = Object.entries(data.commission?.earned || {});
  const pending = Object.entries(data.commission?.pending || {});
  const anyCommission = earned.length > 0 || pending.length > 0;
  return (
    <div className="space-y-5">
      {s && (
        <section className="card p-6" aria-label="Sales">
          <div className="grid grid-cols-2 gap-6 lg:grid-cols-4">
            <Figure label="PO value" value={compact(s.po_php_minor)} title={php(s.po_php_minor)} note={`${s.pos} POs`} tone="blue" />
            <Figure label="Revenue invoiced" value={compact(s.revenue_php_minor)} title={php(s.revenue_php_minor)} />
            <Figure label="Gross profit" value={compact(s.gp_php_minor)} title={php(s.gp_php_minor)} note={s.gp_margin_pct != null ? `${s.gp_margin_pct}% margin` : null} />
            <Figure label="Target attainment" value={pct(s.attainment_pct)} note={s.target_php_minor ? `of ${compact(s.target_php_minor)}` : "No target set"}
              tone={s.attainment_pct >= 100 ? "green" : undefined} />
          </div>
          {s.target_php_minor ? <Meter value={s.attainment_pct} className="mt-5" /> : null}
          <dl className="mt-5 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
            <div><dt className="text-white/50">Visits</dt><dd className="text-lg font-semibold tabular-nums">{s.visits}</dd></div>
            <div><dt className="text-white/50">RFQs</dt><dd className="text-lg font-semibold tabular-nums">{s.rfqs}</dd></div>
            <div><dt className="text-white/50">Quotations sent</dt><dd className="text-lg font-semibold tabular-nums">{s.quotes}</dd></div>
            <div><dt className="text-white/50">Quote win rate</dt><dd className="text-lg font-semibold tabular-nums">{pct(s.quote_win_rate_pct)}</dd></div>
          </dl>
        </section>
      )}
      <div className="grid gap-5 lg:grid-cols-2">
        {e && (
          <Card title="Service work">
            <div className="grid grid-cols-3 gap-4">
              <Figure label="Tickets" value={e.tickets} note={`${e.resolved} resolved`} />
              <Figure label="Avg response" value={e.response_minutes == null ? "-" : `${Math.round(e.response_minutes)}m`} />
              <Figure label="Avg resolution" value={e.resolution_hours == null ? "-" : `${e.resolution_hours}h`} />
            </div>
          </Card>
        )}
        <Card title="Attendance and tasks">
          <div className="grid grid-cols-3 gap-4">
            <Figure label="Attendance" value={pct(a?.attendance_rate_pct)} note={a ? `${a.days_present} days in` : "No time records yet"} />
            <Figure label="Times late" value={a ? a.late_count : "-"} note={a?.late_minutes ? `${a.late_minutes} min in all` : null} />
            <Figure label="Tasks done" value={pct(t?.task_completion_pct)} note={t ? `${t.tasks_done} of ${t.tasks}` : "No tasks"} />
          </div>
        </Card>
        <Card title="Against targets">
          <Checks checks={data.checks || []} />
          {data.score_pct != null && <p className="mt-3 text-sm text-white/60">{data.score_pct}% of measured targets met.</p>}
        </Card>
        {(s || anyCommission) && (
          <Card title="Commission">
            {!anyCommission && <p className="text-sm text-white/55">No commission in this period yet.</p>}
            {anyCommission && earned.length === 0 && <p className="text-sm text-white/55">Nothing approved yet in this period.</p>}
            {earned.map(([cur, v]) => <p key={cur} className="text-3xl font-bold tabular-nums">{money(v, cur)}</p>)}
            {earned.length > 0 && <p className="text-xs text-white/50">Earned (approved runs)</p>}
            {pending.length > 0 && (
              <p className="mt-2 text-sm text-white/60">{pending.map(([cur, v]) => money(v, cur)).join(", ")} awaiting approval</p>)}
            <ul className="mt-3 space-y-1 text-sm">
              {(data.commission?.lines || []).map((ln) => (
                <li key={`${ln.run_id}`} className="flex justify-between gap-3">
                  {commissionLink ? <Link to={`/kpi/commissions/${ln.run_id}`} className="text-jb-soft hover:underline">{ln.number} · {ln.period}</Link>
                    : <span className="text-white/80">{ln.number} · {ln.period}</span>}
                  <span className="tabular-nums text-white/70">{money(ln.amount_minor, ln.currency)} · {human(ln.status)}</span>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
      {trend.length > 0 && (
        <Card title="Last six months">
          <div className="grid grid-cols-2 gap-5 sm:grid-cols-4">
            {s && <TrendCell label="PO value" points={trend.map((r) => ({ m: r.month, v: r.po_php_minor }))} money />}
            <TrendCell label="Attendance" suffix="%" points={trend.map((r) => ({ m: r.month, v: r.attendance_rate_pct }))} />
            <TrendCell label="Tasks done" suffix="%" points={trend.map((r) => ({ m: r.month, v: r.task_completion_pct }))} />
            {e && <TrendCell label="Response (min)" points={trend.map((r) => ({ m: r.month, v: r.response_minutes }))} />}
          </div>
        </Card>
      )}
    </div>
  );
}

function TrendCell({ label, points, suffix, money: isMoney }) {
  return (
    <div>
      <p className="mb-1 text-xs text-white/50">{label}</p>
      <Spark points={points} label={label} suffix={suffix} money={isMoney} />
    </div>
  );
}

export function Loading({ error, data }) {
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="py-10 text-center text-sm text-white/40">Loading…</p>;
  return null;
}
