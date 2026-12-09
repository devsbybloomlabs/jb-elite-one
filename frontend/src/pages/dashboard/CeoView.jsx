import { lazy, Suspense, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Link } from "react-router-dom";
import { useRiseSelf } from "@/lib/motion";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { fmtMonth, localToday, plural } from "@/lib/format";
import { useCompanies } from "@/lib/companies";
import { Badge, Input, Select } from "@/components/ui";
import { label as nice } from "@/components/biz";
import { filterParams, pctText, php } from "./util";
import InfoTip from "@/components/ui/InfoTip";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/shadcn/tabs";
import { useSpotlight } from "@/components/ui/motion/Spotlight";
import CountUp from "@/components/ui/motion/CountUp";

// the dotted office map is its own chunk, loaded only when the full Command Deck opens
const WorldMap = lazy(() => import("@/components/ui/motion/WorldMap"));
// PLACEHOLDER: office points. Makati, Singapore and Bangkok are where the seeded field data sits; the US office city is
// not known yet (docs/CLIENT-BLOCKERS.md), so it is pinned at Los Angeles until the client confirms.
const OFFICES = [
  { key: "PH", label: "PH", name: "Philippines (head office)", company: "JBE-PH", lat: 14.55, lng: 121.02 },
  { key: "SG", label: "SG", name: "Singapore", company: "JBE-SG", lat: 1.35, lng: 103.82 },
  { key: "TH", label: "TH", name: "Thailand", company: "JBE-TH", lat: 13.75, lng: 100.52 },
  { key: "US", label: "US", name: "United States", company: "JBE-US", lat: 34.05, lng: -118.24 },
];

/** The four offices on a dotted map with lines drawing in from head office (World Map). */
function Offices({ companies }) {
  const shown = OFFICES.filter((o) => !companies?.length || companies.includes(o.company));
  return (
    <section className="card p-5" aria-label="Our offices">
      <div className="grid items-center gap-4 lg:grid-cols-[minmax(0,1fr)_14rem]">
        <div className="lg:col-start-2 lg:row-start-1">
          <h2 className="card-title">Our offices</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {shown.map((o) => (
              <li key={o.key} className="flex items-center gap-2.5">
                <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-jb" />
                <span className="min-w-0 flex-1 text-white/85">{o.name}</span>
                <span className="text-xs tabular-nums text-white/45">{o.company}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="mx-auto aspect-[800/434] w-full max-w-[640px] lg:col-start-1 lg:row-start-1">
          <Suspense fallback={null}>
            <WorldMap places={shown} links={shown.filter((o) => o.key !== "PH").map((o) => ["PH", o.key])} />
          </Suspense>
        </div>
      </div>
    </section>
  );
}

export const EMPTY_FILTERS = { period: "month", start: "", company_id: "", country: "", department: "", supplier: "", product_line: "" };

/** CEO-05: company, country, department, supplier, product line and period. */
export function FilterBar({ filters, setFilters }) {
  const { data: o } = useApi("/dashboard/ceo/options");
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }));
  const all = (label) => [{ value: "", label }];
  const [open, setOpen] = useState(false);  // phones keep the filters folded until asked for
  const active = ["company_id", "country", "department", "supplier", "product_line"].filter((k) => filters[k]).length;
  return (
    <section className="card p-4" aria-label="CEO view filters">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
              className="flex min-h-11 w-full items-center justify-between text-left text-[15px] font-semibold sm:hidden">
        <span>Filters{active ? ` (${active} on)` : ""}<span className="ml-2 font-normal text-white/55">{filters.period === "month" ? "This month" : filters.period === "quarter" ? "This quarter" : "This year"}</span></span>
        <ChevronDown size={18} aria-hidden className={`text-white/55 transition ${open ? "rotate-180" : ""}`} />
      </button>
      <div className={`${open ? "mt-3 grid" : "hidden sm:grid"} grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7`}>
        <Select label="Period" value={filters.period} onChange={set("period")}
          options={[{ value: "month", label: "Month" }, { value: "quarter", label: "Quarter" }, { value: "year", label: "Year" }]} />
        {/* no empty mm/dd/yyyy box: until a date is picked the period is the one containing today */}
        <Input label="Date in period" type="date" value={filters.start || localToday()} onChange={set("start")} />
        <Select label="Company" value={filters.company_id} onChange={set("company_id")}
          options={all("All companies").concat((o?.companies || []).map((c) => ({ value: c.id, label: c.name })))} />
        <Select label="Country" value={filters.country} onChange={set("country")}
          options={all("All countries").concat((o?.countries || []).map((c) => ({ value: c, label: c })))} />
        <Select label="Department" value={filters.department} onChange={set("department")}
          options={all("All departments").concat((o?.departments || []).map((d) => ({ value: d, label: d })))} />
        <Select label="Supplier" value={filters.supplier} onChange={set("supplier")}
          options={all("All suppliers").concat((o?.suppliers || []).map((s) => ({ value: s.code, label: s.name })))} />
        <Select label="Product line" value={filters.product_line} onChange={set("product_line")}
          options={all("All product lines").concat((o?.product_lines || []).map((p) => ({ value: p, label: nice(p) })))} />
      </div>
    </section>
  );
}

const HEAD_LINK = { revenue: "/finance/sales-invoices", gross_profit: "/finance/reports", cash: "/finance" };

function HeadCard({ h, index = 0, from }) {
  const riseRef = useRiseSelf(index);
  const { can } = useAuth();
  const to = h.key === "bookings" ? `/logistics?status=&from=${from}` : HEAD_LINK[h.key];  // SVC-02: the figure opens its records
  const link = to && can(to.split("/")[1].split("?")[0]) ? to : null;
  const floor = h.target_kind === "floor";
  const ratio = h.target_minor ? Math.min(1, Math.max(0, h.value_minor / h.target_minor)) : null;
  const spot = useSpotlight();  // a soft JB blue light under the pointer, dark mode only
  return (
    <div ref={riseRef} className="card jb-spotlight relative p-4" data-testid={`headline-${h.key}`} data-metric="" {...spot}>
      <div className="flex items-start justify-between gap-2">
        <p className="flex items-center gap-1 text-xs text-white/50">{link ? <Link to={link} className="after:absolute after:inset-0 hover:underline">{h.label}</Link> : h.label}<span className="relative z-10"><InfoTip label={h.label} size={12} /></span></p>
        {/* a cash floor is a line not to cross, not a goal: "+3036% vs floor" said nothing, above or below does */}
        {h.delta_pct != null && (floor
          ? <Badge tone={h.delta_pct >= 0 ? "green" : "amber"}>{h.delta_pct >= 0 ? "Above floor" : "Below floor"}</Badge>
          : <Badge tone={h.delta_pct >= 0 ? "green" : "amber"}>{h.delta_pct >= 0 ? "+" : ""}{h.delta_pct}% vs target</Badge>)}
      </div>
      <p className="mt-2 text-2xl font-bold tabular-nums"><CountUp value={php(h.value_minor)} /></p>
      {ratio != null && !floor && (
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/[0.06]" aria-hidden>
          <div className="jb-bar-grow h-full rounded-full bg-jb" style={{ width: `${Math.max(2, ratio * 100)}%` }} />
        </div>
      )}
      <dl className="mt-2 grid grid-cols-2 gap-x-2 text-xs">
        <dt className="text-white/45">{floor ? "Floor" : "Target"}</dt>
        <dd className="text-right tabular-nums text-white/75">{h.target_minor != null ? php(h.target_minor) : "not set"}</dd>
        <dt className="text-white/45">{h.key === "cash" ? "Period end" : "AI forecast"}</dt>
        <dd className="text-right tabular-nums text-white/75">{h.forecast_minor != null ? php(h.forecast_minor) : "n/a"}</dd>
        {h.margin_pct != null && <><dt className="text-white/45">Margin</dt><dd className="text-right tabular-nums text-white/75">{h.margin_pct}%</dd></>}
      </dl>
    </div>
  );
}

function Tile({ title, value, sub, to }) {
  const { can } = useAuth();
  const body = (
    <>
      <p className="flex items-center gap-1 text-xs text-white/50">{title}<InfoTip label={title} size={12} /></p>
      <p className="mt-1 text-lg font-semibold tabular-nums">{value}</p>
      {sub && <p className="text-xs text-white/45">{sub}</p>}
    </>
  );
  const mod = to?.split("/")[1];
  return to && can(mod) ? <Link to={to} data-metric="" className="rounded-xl bg-white/[0.03] p-3 hover:bg-white/[0.06]">{body}</Link>
    : <div data-metric="" className="rounded-xl bg-white/[0.03] p-3">{body}</div>;
}

function Operations({ ops }) {
  const { can } = useAuth();
  return (
    <section className="card p-5" aria-label="Operations">
      <h2 className="card-title">Operations</h2>
      <p className="card-sub">Money in and out, and orders running late. Open quotations, purchase orders and deliveries are under Live today.</p>
      <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-3">
        {ops.collections && <Tile title="Collections this period" value={php(ops.collections.collected_minor)}
          sub={`${ops.collections.receipts} receipts · ${ops.collections.overdue_count} invoices overdue`} to="/finance/sales-invoices" />}
        {ops.receivables && <Tile title="Receivables" value={php(ops.receivables.open_minor)} sub={`${php(ops.receivables.overdue_minor)} overdue`} to="/finance/sales-invoices" />}
        {ops.payables && <Tile title="Payables" value={php(ops.payables.open_minor)} sub={`${php(ops.payables.due_30_minor)} due in 30 days`} to="/finance/purchase-invoices" />}
      </div>
      <h3 className="mt-4 text-sm font-semibold">Delayed orders ({ops.delayed_orders.count})</h3>
      <ul className="mt-1 divide-y divide-white/[0.05] text-sm">
        {ops.delayed_orders.items.map((o) => {
          const row = <><span className="shrink-0 font-mono text-xs text-white/50">{o.number}</span><span className="min-w-0 flex-1 truncate">{o.customer}</span>
            <span className="text-xs text-rose-300">{o.days_late > 0 ? `${plural(o.days_late, "day")} late` : "Delayed"}</span></>;
          return <li key={o.id}>{can("logistics") ? <Link to={o.link} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
        })}
        {!ops.delayed_orders.items.length && <li className="py-3 text-white/40">No delayed orders.</li>}
      </ul>
    </section>
  );
}

/** A headline figure in the Performance tabs: large value, label with its "i". */
function Big({ k, v, hint, tone }) {
  return (
    <div className="min-w-0" data-metric="">
      <p className={`text-[28px] font-bold leading-none tracking-tight tabular-nums ${tone || "text-white"}`} data-testid="perf-value">{v}</p>
      <p className="mt-2 flex items-center gap-1 text-[13px] text-white/65">{k}<InfoTip label={k} text={hint} size={12} /></p>
    </div>
  );
}

const hours = (v) => {
  if (v == null) return "n/a";
  if (v < 1 / 60) return "under 1 min";
  return v < 1 ? `${Math.round(v * 60)} min` : `${Math.round(v * 10) / 10} h`;
};

const PERF_TAB = "jb_ceo_perf_tab";

function SeeAll({ to, label }) {
  const { can } = useAuth();
  const mod = to.split("/")[1];
  return can(mod) ? <Link to={to} className="mt-4 inline-block text-[13px] font-semibold text-jb-soft hover:underline">{label}</Link> : null;
}

/** CEO-04, regrouped (P11.1): one subject per tab, at most four headline figures each, details one click away. */
function Performance({ p }) {
  const { can } = useAuth();
  const vc = p.visit_conversion, svc = p.service, k = p.kpis, comm = p.commissions, comp = p.competitors;
  const tabs = [
    vc && { key: "sales", label: "Sales conversion" },
    svc && { key: "service", label: "Service" },
    k && { key: "kpis", label: "KPIs and commissions" },
    p.engineers?.length > 0 && { key: "engineers", label: "Engineers" },
    p.machines && { key: "machines", label: "Machines" },
    comp && can("intel") && { key: "competitors", label: "Competitors" },
    { key: "companies", label: "By company" },
  ].filter(Boolean);
  const [tab, setTabState] = useState(() => {
    const t = localStorage.getItem(PERF_TAB);
    return tabs.some((x) => x.key === t) ? t : tabs[0].key;
  });
  const setTab = (t) => { setTabState(t); localStorage.setItem(PERF_TAB, t); };
  const grid = "mt-5 grid grid-cols-2 gap-x-6 gap-y-6 sm:grid-cols-4";
  return (
    <section className="card min-w-0 p-5" aria-label="Performance">
      <h2 className="card-title">Performance</h2>
      <p className="card-sub">One subject at a time. Pick a tab.</p>
      <Tabs value={tab} onValueChange={setTab} className="mt-3">
        <TabsList className="[mask-image:linear-gradient(90deg,#000_calc(100%-32px),transparent)] [-webkit-mask-image:linear-gradient(90deg,#000_calc(100%-32px),transparent)] sm:[mask-image:none] sm:[-webkit-mask-image:none]">
          {tabs.map((t) => <TabsTrigger key={t.key} value={t.key}>{t.label}</TabsTrigger>)}
        </TabsList>
        {vc && <TabsContent value="sales">
          <h3 className="sr-only">Visit conversion</h3>
          <div className={grid}>
            <Big k="Visits" v={vc.visits ?? 0} />
            <Big k="Visit to RFQ" v={pctText(vc.visit_to_rfq_pct)} hint={vc.definitions?.visit_to_rfq_pct} />
            <Big k="Quoted RFQ to PO" v={pctText(vc.quote_to_po_pct)} hint={vc.definitions?.quote_to_po_pct} />
            <Big k="Quote win rate" v={pctText(vc.quote_win_rate_pct)} hint={vc.definitions?.quote_win_rate_pct} />
          </div>
          <p className="mt-4 text-[13px] text-white/55">RFQ to quote: {pctText(vc.rfq_to_quote_pct)}. Each rate follows the same visits or requests through the funnel.</p>
          <SeeAll to="/kpi/funnel" label="See the full funnel" />
        </TabsContent>}
        {svc && <TabsContent value="service">
          <h3 className="sr-only">Machine and service issues</h3>
          <div className={grid}>
            <Big k="Open tickets" v={svc.open_tickets} />
            <Big k="At risk / past SLA" v={`${svc.sla_at_risk} / ${svc.sla_breached}`} tone={svc.sla_breached ? "text-amber-300" : undefined} />
            <Big k="First-time fix" v={pctText(svc.summary?.first_time_fix_pct)} />
            <Big k="Avg resolution" v={hours(svc.summary?.resolution_hours)} />
          </div>
          <p className="mt-4 text-[13px] text-white/55">Repeat failures: {svc.summary?.repeat_failures ?? 0}.</p>
          <SeeAll to="/service/metrics" label="See service metrics" />
        </TabsContent>}
        {k && <TabsContent value="kpis">
          <h3 className="sr-only">KPIs and commissions</h3>
          <div className={grid}>
            <Big k="Sales target attainment" v={pctText(k.sales?.attainment_pct)} />
            <Big k="GP margin" v={pctText(k.sales?.gp_margin_pct)} />
            <Big k="Attendance" v={pctText(k.people?.attendance_rate_pct)} />
            {comm && <Big k="Commissions earned" v={php(comm.total_minor)} hint={`From ${comm.runs} approved, in-payroll or paid runs; cancelled and rejected runs are left out.`} />}
          </div>
          {comm?.pending_minor > 0 && <p className="mt-4 text-[13px] text-white/55">Commissions pending approval: {php(comm.pending_minor)}.</p>}
          <SeeAll to="/kpi" label="See the KPI dashboard" />
        </TabsContent>}
        {p.engineers?.length > 0 && <TabsContent value="engineers">
          <h3 className="sr-only">Engineer performance</h3>
          <ol className="mt-4 grid gap-1">
            {p.engineers.slice(0, 5).map((e) => (
              <li key={e.user_id} className="flex items-center justify-between gap-3 rounded-xl px-1 py-2 text-[15px]">
                <span className="min-w-0 truncate">{e.name}</span>
                <span className="shrink-0 tabular-nums text-white/65">{e.jobs_completed} jobs · <span className="text-white">{pctText(e.first_time_fix_pct)}</span> first-time fix</span>
              </li>
            ))}
          </ol>
          <SeeAll to="/service/metrics" label="See all engineers" />
        </TabsContent>}
        {p.machines && <TabsContent value="machines">
          <h3 className="sr-only">Machines at risk</h3>
          <ul className="mt-4 grid gap-1">
            {p.machines.slice(0, 5).map((m) => (
              <li key={m.serial_no} className="flex items-center justify-between gap-3 py-2 text-[15px]">
                {can("service") ? <Link to={m.link} className="min-w-0 truncate hover:underline">{m.serial_no} · {m.customer_name}</Link> : <span className="min-w-0 truncate">{m.serial_no} · {m.customer_name}</span>}
                <Badge tone={m.risk === "high" ? "red" : "amber"}>{m.risk}</Badge>
              </li>
            ))}
            {!p.machines.length && <li className="py-2 text-white/55">No machines flagged.</li>}
          </ul>
          <SeeAll to="/service/machines" label="See all machines" />
        </TabsContent>}
        {comp && can("intel") && <TabsContent value="competitors">
          <h3 className="sr-only">Competitor opportunities</h3>
          <div className={grid}>
            <Big k="Accounts" v={comp.accounts ?? 0} />
            <Big k="Competitor units" v={comp.units ?? 0} />
          </div>
          <ul className="mt-4 text-[14px] text-white/70">{(comp.top || []).slice(0, 3).map((t, i) => <li key={t.customer_code || i} className="truncate py-0.5">{t.customer_name || t.customer_code}{t.units ? ` · ${t.units} units` : ""}</li>)}</ul>
          <SeeAll to="/intel/competitors" label="See competitors" />
        </TabsContent>}
        <TabsContent value="companies">
          <h3 className="sr-only">Country and company performance</h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[420px] text-sm">
              <thead><tr className="text-left text-xs text-white/55"><th className="py-2 font-normal">Company</th><th className="font-normal">Country</th>
                <th className="text-right font-normal">Bookings</th><th className="text-right font-normal">Revenue</th><th className="text-right font-normal">Gross profit</th></tr></thead>
              <tbody>{p.by_company.map((c) => (
                <tr key={c.company_id} className="border-t border-white/[0.05]"><td className="py-2">{c.name}</td><td>{c.country}</td>
                  <td className="text-right tabular-nums">{php(c.bookings_minor)}</td>
                  <td className="text-right tabular-nums">{c.revenue_minor != null ? php(c.revenue_minor) : "n/a"}</td>
                  <td className="text-right tabular-nums">{c.gross_profit_minor != null ? php(c.gross_profit_minor) : "n/a"}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </TabsContent>
      </Tabs>
    </section>
  );
}

/** "2026-12" -> "Dec 2026", "2026-Q4" -> "Q4 2026", "2026" stays. */
const periodWords = (p) => {
  const q = String(p || "").match(/^(\d{4})-Q([1-4])$/);
  if (q) return `Q${q[2]} ${q[1]}`;
  return /^\d{4}-\d{2}$/.test(String(p)) ? fmtMonth(p) : p;
};

/** CEO-02..04: headline against target and forecast, operations and performance for the chosen filters. */
export default function CeoView({ filters }) {
  const { data, error, loading } = useApi("/dashboard/ceo", filterParams(filters));
  const companyName = Object.fromEntries(useCompanies().map((c) => [c.value, c.label]));
  if (error) return <div role="alert" className="card p-4 text-sm text-white/70">{error}</div>;
  if (!data) return <div className="grid animate-pulse gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">{[...Array(4)].map((_, i) => <div key={i} className="h-32 rounded-card bg-ink-800" />)}</div>;
  const fa = data.filters_applied;
  return (
    <div className={`space-y-4 transition-opacity ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
      <section aria-label="Headline against target and forecast">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <h2 className="text-sm font-semibold text-white/80">{periodWords(fa.label)} · {fa.companies.length === 1 ? (companyName[fa.companies[0]] || fa.companies[0]) : `${fa.companies.length} companies`}</h2>
          <p className="text-xs text-white/40">Targets are placeholders until the client's targets arrive</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{data.headline.map((h, i) => <HeadCard key={h.key} h={h} index={i} from={fa.start} />)}</div>
        {fa.notes?.length > 0 && <ul className="mt-2 space-y-0.5 text-xs text-white/45">{fa.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      </section>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[2fr_3fr] [&>*]:min-w-0">
        <Operations ops={data.operations} />
        <Performance p={data.performance} />
      </div>
      <Offices companies={fa.companies} />
    </div>
  );
}
