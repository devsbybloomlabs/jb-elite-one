import { Link } from "react-router-dom";
import { useRiseSelf } from "@/lib/motion";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { localToday } from "@/lib/format";
import { Badge, Input, Select } from "@/components/ui";
import { label as nice } from "@/components/biz";
import { filterParams, pctText, php } from "./util";

export const EMPTY_FILTERS = { period: "month", start: "", company_id: "", country: "", department: "", supplier: "", product_line: "" };

/** CEO-05: company, country, department, supplier, product line and period. */
export function FilterBar({ filters, setFilters }) {
  const { data: o } = useApi("/dashboard/ceo/options");
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }));
  const all = (label) => [{ value: "", label }];
  return (
    <section className="card p-4" aria-label="CEO view filters">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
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

function HeadCard({ h, index = 0 }) {
  const riseRef = useRiseSelf(index);
  const floor = h.target_kind === "floor";
  const ratio = h.target_minor ? Math.min(1, Math.max(0, h.value_minor / h.target_minor)) : null;
  return (
    <div ref={riseRef} className="card p-4" data-testid={`headline-${h.key}`}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs text-white/50">{h.label}</p>
        {h.delta_pct != null && (
          <Badge tone={h.delta_pct >= 0 ? "green" : "amber"}>{h.delta_pct >= 0 ? "+" : ""}{h.delta_pct}% vs {floor ? "floor" : "target"}</Badge>
        )}
      </div>
      <p className="mt-2 text-2xl font-bold tabular-nums">{php(h.value_minor)}</p>
      {ratio != null && !floor && (
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/[0.06]" aria-hidden>
          <div className="h-full rounded-full bg-jb" style={{ width: `${Math.max(2, ratio * 100)}%` }} />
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
      <p className="text-xs text-white/50">{title}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums">{value}</p>
      {sub && <p className="text-xs text-white/45">{sub}</p>}
    </>
  );
  const mod = to?.split("/")[1];
  return to && can(mod) ? <Link to={to} className="rounded-xl bg-white/[0.03] p-3 hover:bg-white/[0.06]">{body}</Link>
    : <div className="rounded-xl bg-white/[0.03] p-3">{body}</div>;
}

function Operations({ ops }) {
  const { can } = useAuth();
  const q = ops.quotations, po = ops.purchase_orders, d = ops.deliveries;
  return (
    <section className="card p-5" aria-label="Operations">
      <h2 className="card-title">Operations</h2>
      <p className="card-sub">Open work across sales, purchasing, logistics and finance</p>
      <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-3">
        {q && <Tile title="Open quotations" value={`${q.open} · ${php(q.value_minor)}`} sub={`${q.pending_approval} waiting for approval`} to="/sales/quotations" />}
        <Tile title="Purchase orders" value={`${po.open} · ${php(po.value_minor)}`} sub={`${po.late} past supplier date`} to="/purchasing/orders" />
        <Tile title="Deliveries" value={`${d.open} open`} sub={`${d.late} late · ${d.due_14} due in 14 days`} to="/logistics" />
        {ops.collections && <Tile title="Collections this period" value={php(ops.collections.collected_minor)}
          sub={`${ops.collections.receipts} receipts · ${ops.collections.overdue_count} invoices overdue`} to="/finance/sales-invoices" />}
        {ops.receivables && <Tile title="Receivables" value={php(ops.receivables.open_minor)} sub={`${php(ops.receivables.overdue_minor)} overdue`} to="/finance/sales-invoices" />}
        {ops.payables && <Tile title="Payables" value={php(ops.payables.open_minor)} sub={`${php(ops.payables.due_30_minor)} due in 30 days`} to="/finance/purchase-invoices" />}
      </div>
      <h3 className="mt-4 text-sm font-semibold">Delayed orders ({ops.delayed_orders.count})</h3>
      <ul className="mt-1 divide-y divide-white/[0.05] text-sm">
        {ops.delayed_orders.items.map((o) => {
          const row = <><span className="shrink-0 font-mono text-xs text-white/50">{o.number}</span><span className="min-w-0 flex-1 truncate">{o.customer}</span>
            <span className="text-xs text-rose-300">{o.days_late} days late</span></>;
          return <li key={o.id}>{can("logistics") ? <Link to={o.link} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
        })}
        {!ops.delayed_orders.items.length && <li className="py-3 text-white/40">No delayed orders.</li>}
      </ul>
    </section>
  );
}

function Stat({ k, v, hint }) {
  return (
    <div className="flex min-w-0 flex-wrap justify-between gap-x-2 py-1 text-sm" title={hint}>
      <span className="min-w-0 text-white/55">{k}</span><span className="ml-auto shrink-0 tabular-nums" data-testid="perf-value">{v}</span>
    </div>
  );
}

const hours = (v) => {
  if (v == null) return "n/a";
  if (v < 1 / 60) return "under 1 min";
  return v < 1 ? `${Math.round(v * 60)} min` : `${Math.round(v * 10) / 10} h`;
};

function Performance({ p }) {
  const { can } = useAuth();
  const vc = p.visit_conversion, svc = p.service, k = p.kpis, comm = p.commissions, comp = p.competitors;
  return (
    <section className="card min-w-0 p-5" aria-label="Performance">
      <h2 className="card-title">Performance</h2>
      <p className="card-sub">Sales conversion, service, machines, competitors, KPIs and commissions</p>
      <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3 [&>*]:min-w-0">
        {vc && <div>
          <h3 className="text-sm font-semibold">Visit conversion</h3>
          <Stat k="Visits" v={vc.visits ?? 0} />
          <Stat k="Visit to RFQ" v={pctText(vc.visit_to_rfq_pct)} hint={vc.definitions?.visit_to_rfq_pct} />
          <Stat k="RFQ to quote" v={pctText(vc.rfq_to_quote_pct)} hint={vc.definitions?.rfq_to_quote_pct} />
          <Stat k="Quoted RFQ to PO" v={pctText(vc.quote_to_po_pct)} hint={vc.definitions?.quote_to_po_pct} />
          <Stat k="Quote win rate" v={pctText(vc.quote_win_rate_pct)} hint={vc.definitions?.quote_win_rate_pct} />
          <p className="mt-1 text-xs text-white/40">Each rate follows the same visits or requests through the funnel, so it stays at or below 100%.</p>
        </div>}
        {svc && <div>
          <h3 className="text-sm font-semibold">Machine and service issues</h3>
          <Stat k="Open tickets" v={svc.open_tickets} /><Stat k="At risk / past SLA" v={`${svc.sla_at_risk} / ${svc.sla_breached}`} />
          <Stat k="First-time fix" v={pctText(svc.summary?.first_time_fix_pct)} /><Stat k="Repeat failures" v={svc.summary?.repeat_failures ?? 0} />
          <Stat k="Avg resolution" v={hours(svc.summary?.resolution_hours)} />
        </div>}
        {k && <div>
          <h3 className="text-sm font-semibold">KPIs and commissions</h3>
          <Stat k="Sales target attainment" v={pctText(k.sales?.attainment_pct)} /><Stat k="GP margin" v={pctText(k.sales?.gp_margin_pct)} />
          <Stat k="Attendance" v={pctText(k.people?.attendance_rate_pct)} />
          {comm && <Stat k={`Commissions earned (${comm.runs} runs)`} v={php(comm.total_minor)}
            hint="Approved, in payroll or paid runs; cancelled and rejected runs are left out" />}
          {comm?.pending_minor > 0 && <Stat k="Commissions pending approval" v={php(comm.pending_minor)} hint="Draft or submitted runs" />}
        </div>}
        {p.engineers?.length > 0 && <div className="md:col-span-2 xl:col-span-1">
          <h3 className="text-sm font-semibold">Engineer performance</h3>
          <table className="mt-1 w-full text-sm">
            <thead><tr className="text-left text-xs text-white/45"><th className="py-1 font-normal">Engineer</th><th className="font-normal">Jobs</th><th className="font-normal">Fix rate</th></tr></thead>
            <tbody>{p.engineers.slice(0, 5).map((e) => (
              <tr key={e.user_id} className="border-t border-white/[0.05]"><td className="py-1">{e.name}</td><td className="tabular-nums">{e.jobs_completed}</td><td className="tabular-nums">{pctText(e.first_time_fix_pct)}</td></tr>
            ))}</tbody>
          </table>
        </div>}
        {p.machines && <div>
          <h3 className="text-sm font-semibold">Machines at risk</h3>
          <ul className="text-sm">
            {p.machines.slice(0, 5).map((m) => (
              <li key={m.serial_no} className="flex justify-between gap-2 py-1">
                {can("service") ? <Link to={m.link} className="min-w-0 truncate hover:underline">{m.serial_no} · {m.customer_name}</Link> : <span className="min-w-0 truncate">{m.serial_no} · {m.customer_name}</span>}
                <Badge tone={m.risk === "high" ? "red" : "amber"}>{m.risk}</Badge>
              </li>
            ))}
            {!p.machines.length && <li className="py-1 text-white/40">No machines flagged.</li>}
          </ul>
        </div>}
        {comp && can("intel") && <div>
          <h3 className="text-sm font-semibold">Competitor opportunities</h3>
          <Stat k="Accounts" v={comp.accounts ?? 0} /><Stat k="Competitor units" v={comp.units ?? 0} />
          <ul className="text-xs text-white/60">{(comp.top || []).slice(0, 3).map((t, i) => <li key={t.customer_code || i} className="truncate py-0.5">{t.customer_name || t.customer_code}{t.units ? ` · ${t.units} units` : ""}</li>)}</ul>
        </div>}
      </div>
      <h3 className="mt-4 text-sm font-semibold">Country and company performance</h3>
      <div className="mt-1 overflow-x-auto">
        <table className="w-full min-w-[420px] text-sm">
          <thead><tr className="text-left text-xs text-white/45"><th className="py-1 font-normal">Company</th><th className="font-normal">Country</th>
            <th className="text-right font-normal">Bookings</th><th className="text-right font-normal">Revenue</th><th className="text-right font-normal">Gross profit</th></tr></thead>
          <tbody>{p.by_company.map((c) => (
            <tr key={c.company_id} className="border-t border-white/[0.05]"><td className="py-1">{c.name}</td><td>{c.country}</td>
              <td className="text-right tabular-nums">{php(c.bookings_minor)}</td>
              <td className="text-right tabular-nums">{c.revenue_minor != null ? php(c.revenue_minor) : "n/a"}</td>
              <td className="text-right tabular-nums">{c.gross_profit_minor != null ? php(c.gross_profit_minor) : "n/a"}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}

/** CEO-02..04: headline against target and forecast, operations and performance for the chosen filters. */
export default function CeoView({ filters }) {
  const { data, error, loading } = useApi("/dashboard/ceo", filterParams(filters));
  if (error) return <div role="alert" className="card p-4 text-sm text-white/70">{error}</div>;
  if (!data) return <div className="grid animate-pulse gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">{[...Array(4)].map((_, i) => <div key={i} className="h-32 rounded-card bg-ink-800" />)}</div>;
  const fa = data.filters_applied;
  return (
    <div className={`space-y-4 transition-opacity ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
      <section aria-label="Headline against target and forecast">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <h2 className="text-sm font-semibold text-white/80">{fa.label} · {fa.companies.length === 1 ? fa.companies[0] : `${fa.companies.length} companies`}</h2>
          <p className="text-xs text-white/40">Targets are placeholders until the client's targets arrive</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{data.headline.map((h, i) => <HeadCard key={h.key} h={h} index={i} />)}</div>
        {fa.notes?.length > 0 && <ul className="mt-2 space-y-0.5 text-xs text-white/45">{fa.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      </section>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[2fr_3fr] [&>*]:min-w-0">
        <Operations ops={data.operations} />
        <Performance p={data.performance} />
      </div>
    </div>
  );
}
