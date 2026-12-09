import { useState } from "react";
import { useRiseSelf } from "@/lib/motion";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtDate, fmtDateTime, fmtMoney } from "@/lib/format";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import Simple from "./dashboard/Simple";
import { Badge } from "@/components/ui";
import { Status } from "@/components/biz";
import AskPanel from "./dashboard/AskPanel";
import CeoView, { EMPTY_FILTERS, FilterBar } from "./dashboard/CeoView";
import Digest from "./dashboard/Digest";
import Reports from "./dashboard/Reports";
import { php } from "./dashboard/util";
import InfoTip from "@/components/ui/InfoTip";
import { CHART_RESIZE_MS } from "@/lib/motion";
import { useChartColors } from "@/lib/theme";
import { reducedMotion } from "@/lib/effects";

const monthLabel = (iso) => new Date(`${iso}T00:00:00`).toLocaleString("en-US", { month: "short" });
const KPI_LINK = { sales_mtd: "/logistics", open_quotes: "/sales/quotations?status=draft,pending_approval,approved,sent", open_pos: "/purchasing/orders", deliveries: "/logistics", inventory: "/inventory" };
const KPI_MODULE = { sales_mtd: "logistics", open_quotes: "sales", open_pos: "purchasing", deliveries: "logistics", inventory: "inventory" };

function Kpi({ k, index = 0 }) {
  const riseRef = useRiseSelf(index);
  const { can } = useAuth();
  const body = (
    <>
      <p className="text-xs text-white/50">{k.label}</p>
      <p className="mt-2 text-[22px] font-bold tabular-nums sm:text-2xl">{k.value_minor != null ? php(k.value_minor) : k.count}</p>
      <p className="mt-1 text-xs text-white/45">
        {k.count != null && k.value_minor != null && <>{k.count} open · </>}{k.sub}
      </p>
      {k.delta_pct != null && <p className={`mt-1 text-xs font-semibold ${k.delta_pct >= 0 ? "text-jb-soft" : "text-rose-400"}`}>{k.delta_pct >= 0 ? "+" : ""}{k.delta_pct}%</p>}
    </>
  );
  const cls = "card block p-4 transition";
  return can(KPI_MODULE[k.key]) ? <Link ref={riseRef} to={KPI_LINK[k.key]} className={`${cls} hover:bg-white/[0.03]`}>{body}</Link> : <div ref={riseRef} className={cls}>{body}</div>;
}

/** P6 SVC-06: today's after-work reports and the service counts, when the API sends them. */
function ServiceToday({ d }) {
  const { can } = useAuth();
  const reports = d.service_reports_today;
  if (reports == null && d.service_open_tickets == null) return null;
  const link = can("service");
  const counts = [
    d.service_open_tickets != null && `${d.service_open_tickets} open tickets`,
    d.service_sla_at_risk != null && `${d.service_sla_at_risk} at risk of missing SLA`,
    d.service_sla_breached != null && `${d.service_sla_breached} past SLA`,
  ].filter(Boolean).join(" · ");
  return (
    <section className="card p-5" aria-label="After-work reports today">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="card-title">After-work reports today</h2>
          <p className="card-sub">{d.service_reports_today_count ?? (reports || []).length} filed{counts ? ` · ${counts}` : ""}</p>
        </div>
        {link && <Link to="/service" className="text-xs font-semibold text-jb-soft hover:underline">Open service</Link>}
      </div>
      <ul className="mt-3 divide-y divide-white/[0.05] text-sm">
        {(reports || []).slice(0, 10).map((r) => {
          const row = (
            <>
              <span className="shrink-0 whitespace-nowrap font-mono text-xs text-white/50">{r.number}</span>
              <span className="min-w-0 flex-1">
                <span className="block truncate">{r.customer_name}{r.serial_no ? <span className="text-white/45"> · {r.serial_no}</span> : null}</span>
                <span className="block truncate text-xs text-white/50">{typeof r.engineer === "string" ? r.engineer : r.engineer?.name}{r.summary ? `: ${r.summary}` : ""}</span>
              </span>
              <Badge tone={r.fixed ? "green" : "amber"}>{r.fixed ? "fixed" : "follow up"}</Badge>
            </>
          );
          const to = r.work_order_id ? `/service/work-orders/${r.work_order_id}` : r.ticket_id ? `/service/tickets/${r.ticket_id}` : null;
          return <li key={r.id}>{link && to ? <Link to={to} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-2.5 hover:text-white sm:flex-nowrap">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
        })}
        {reports && !reports.length && <li className="py-4 text-white/40">No reports filed yet today.</li>}
      </ul>
    </section>
  );
}

function Tip({ active, payload }) {
  if (!active || !payload?.length) return null;
  return <div className="rounded-full bg-ink-600 px-3 py-1 text-xs font-semibold shadow-lg">{fmtMoney(payload[0].value, "PHP")}</div>;
}

/** The Simplified or Full choice: kept in this browser and on the user's saved preferences (P14B). */
function useCeoView() {
  const { user } = useAuth();
  const [view, setViewState] = useState(() => {
    try { return localStorage.getItem(`jb_ceo_view:${user?.id}`) || user?.prefs?.ceo_view || "simplified"; } catch { return user?.prefs?.ceo_view || "simplified"; }
  });
  const setView = (v) => {
    setViewState(v);
    try { localStorage.setItem(`jb_ceo_view:${user?.id}`, v); } catch { /* private mode */ }
    api.patch("/auth/me/prefs", { ceo_view: v }).catch(() => {});
  };
  return [view, setView];
}

function ViewToggle({ view, setView }) {
  const opts = [{ value: "simplified", label: "Simplified" }, { value: "full", label: "Full" }];
  return (
    <div role="group" data-tour="ceo-view" aria-label="Dashboard view" className="flex rounded-full bg-white/[0.06] p-1">
      {opts.map((o) => (
        <button key={o.value} type="button" aria-pressed={view === o.value} onClick={() => setView(o.value)} data-testid={`ceo-view-${o.value}`}
          className={`min-h-9 rounded-full px-4 py-1.5 text-[13px] font-semibold transition active:scale-[0.97] ${view === o.value ? "bg-jb text-black" : "text-white/65 hover:text-white"}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export default function Dashboard() {
  const [view, setView] = useCeoView();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2.5">
        <div className="flex items-center gap-1.5"><h1 className="text-[22px] font-bold tracking-tight sm:text-2xl">Command Deck<span className="ml-2 hidden align-middle text-[11px] font-medium tracking-normal text-white/40 min-[420px]:inline">CEO dashboard</span></h1><InfoTip label="Command Deck" size={16} /></div>
        <ViewToggle view={view} setView={setView} />
      </div>
      {view === "simplified" ? <Simple onShowFull={() => setView("full")} /> : <FullView />}
    </div>
  );
}

function FullView() {
  const cc = useChartColors();
  const { data: d, error } = useApi("/dashboard");
  const { can } = useAuth();
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  if (error) return <div role="alert" className="card p-6 text-sm text-white/70">{error}</div>;
  if (!d) return <div className="grid animate-pulse gap-4 md:grid-cols-5" aria-busy="true">{[...Array(5)].map((_, i) => <div key={i} className="h-28 rounded-card bg-ink-800" />)}</div>;
  const cur = d.sales_by_month.at(-1)?.month;
  return (
    <>
      <p className="text-xs text-white/40">Live figures in PHP at the latest BSP rate · {fmtDateTime(d.as_of)}</p>
      <AskPanel />
      <FilterBar filters={filters} setFilters={setFilters} />
      <CeoView filters={filters} />
      <h2 className="pt-2 text-sm font-semibold text-white/80">Live today</h2>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">{d.kpis.map((k, i) => <Kpi key={k.key} k={k} index={i} />)}</div>
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
        <section className="card p-5" aria-label="Sales by month">
          <h2 className="card-title">Sales by month</h2>
          <p className="card-sub">Customer orders booked, last 12 months</p>
          <div className="mt-4 h-[240px]">
            <div className="h-full w-full overflow-x-clip"><ResponsiveContainer width="100%" height="100%" debounce={CHART_RESIZE_MS}>
              <BarChart data={d.sales_by_month} margin={{ top: 8, right: 0, left: -4, bottom: 0 }} barCategoryGap="22%">
                <XAxis dataKey="month" tickFormatter={monthLabel} axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.45)", fontSize: 11 }} />
                <YAxis axisLine={false} tickLine={false} width={64} tickFormatter={php} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 11 }} />
                <Tooltip cursor={false} content={<Tip />} />
                <Bar isAnimationActive={!reducedMotion()} dataKey="php_minor" radius={[6, 6, 6, 6]}>
                  {d.sales_by_month.map((m) => <Cell key={m.month} fill={m.month === cur ? "#1F99DD" : cc.muted} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer></div>
          </div>
        </section>
        <section className="card p-5" aria-label="Deliveries">
          <h2 className="card-title">Deliveries</h2>
          <p className="card-sub">{d.deliveries.late} late · {d.deliveries.due_14} due in 14 days · {d.deliveries.awaiting_stock} waiting for stock
            {d.deliveries.on_time_pct_90d != null && ` · ${d.deliveries.on_time_pct_90d}% on time (90 days)`}</p>
          <ul className="mt-3 divide-y divide-white/[0.05] text-sm">
            {d.deliveries.items.map((o) => {
              const row = <><span className="w-full truncate sm:w-auto sm:min-w-0 sm:flex-1">{o.customer}</span><Status value={o.status} />
                <span className={`ml-auto text-xs sm:w-24 sm:text-right ${o.late ? "text-rose-300" : "text-white/50"}`}>{fmtDate(o.committed_date)}</span></>;
              return <li key={o.id}>{can("logistics") ? <Link to={`/logistics/orders/${o.id}`} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-2.5 hover:text-white sm:flex-nowrap">{row}</Link> : <div className="flex flex-wrap items-center gap-x-2 gap-y-1 py-2.5 sm:flex-nowrap">{row}</div>}</li>;
            })}
            {!d.deliveries.items.length && <li className="py-4 text-white/40">No open deliveries.</li>}
          </ul>
        </section>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card p-5" aria-label="Open quotations">
          <h2 className="card-title">Open quotations</h2>
          <p className="card-sub">{d.quotations.open} open worth {php(d.quotations.value_minor)} · {d.quotations.pending_approval} waiting for approval</p>
          <ul className="mt-3 divide-y divide-white/[0.05] text-sm">
            {d.quotations.items.map((q) => {
              const row = <><span className="w-full truncate sm:w-auto sm:min-w-0 sm:flex-1">{q.customer}</span><Status value={q.status} /><span className="ml-auto tabular-nums sm:w-32 sm:text-right">{fmtMoney(q.total_minor, q.currency)}</span></>;
              return <li key={q.id}>{can("sales") ? <Link to={`/sales/quotations/${q.id}`} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-2.5 hover:text-white sm:flex-nowrap">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
            })}
          </ul>
        </section>
        <section className="card p-5" aria-label="Inventory">
          <h2 className="card-title">Inventory and purchasing</h2>
          <p className="card-sub">{php(d.inventory.value_minor)} at cost · {d.purchase_orders.open} open POs ({php(d.purchase_orders.value_minor)}), {d.purchase_orders.late} overdue</p>
          {/* only places that hold stock, biggest first, eight at most (a long tail of empty test locations made this 1,500 px tall) */}
          {(() => { const locs = d.inventory.locations.filter((l) => l.value_php_minor > 0 || l.low > 0).sort((a, b) => b.value_php_minor - a.value_php_minor);
            const shown = locs.slice(0, 8);
            return (<>
          <ul className="mt-3 space-y-2 text-sm">
            {shown.map((l) => (
              <li key={l.location} className="flex items-center gap-3">
                <span className="w-20 text-white/70">{l.location}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
                  <div className="h-full rounded-full bg-jb" style={{ width: `${Math.max(3, (l.value_php_minor / Math.max(...shown.map((x) => x.value_php_minor), 1)) * 100)}%` }} />
                </div>
                <span className="w-24 text-right tabular-nums text-white/70">{php(l.value_php_minor)}</span>
                {l.low > 0 ? <Badge tone="amber">{l.low} low</Badge> : <span className="w-12" />}
              </li>
            ))}
            {!locs.length && <li className="text-white/40">No stock on hand.</li>}
          </ul>
          {locs.length > shown.length && can("inventory") && <Link to="/inventory" className="mt-3 inline-flex min-h-11 items-center text-[13px] font-semibold text-jb-soft hover:underline">See all {locs.length} locations</Link>}
            </>); })()}
        </section>
      </div>
      <Digest />
      <ServiceToday d={d} />
      <Reports filters={filters} />
    </>
  );
}
