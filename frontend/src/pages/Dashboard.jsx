import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, Sparkles } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge } from "@/components/ui";
import { Status } from "@/components/biz";

const php = (minor) => "PHP " + new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format((minor || 0) / 100);
const monthLabel = (iso) => new Date(`${iso}T00:00:00`).toLocaleString("en-US", { month: "short" });
const KPI_LINK = { sales_mtd: "/logistics", open_quotes: "/sales/quotations", open_pos: "/purchasing/orders", deliveries: "/logistics", inventory: "/inventory" };
const KPI_MODULE = { sales_mtd: "logistics", open_quotes: "sales", open_pos: "purchasing", deliveries: "logistics", inventory: "inventory" };

function Kpi({ k }) {
  const { can } = useAuth();
  const body = (
    <>
      <p className="text-xs text-white/50">{k.label}</p>
      <p className="mt-2 text-2xl font-bold tabular-nums">{k.value_minor != null ? php(k.value_minor) : k.count}</p>
      <p className="mt-1 text-xs text-white/45">
        {k.count != null && k.value_minor != null && <>{k.count} open · </>}{k.sub}
      </p>
      {k.delta_pct != null && <p className={`mt-1 text-xs font-semibold ${k.delta_pct >= 0 ? "text-jb-soft" : "text-rose-400"}`}>{k.delta_pct >= 0 ? "+" : ""}{k.delta_pct}%</p>}
    </>
  );
  const cls = "card rise block p-4 transition";
  return can(KPI_MODULE[k.key]) ? <Link to={KPI_LINK[k.key]} className={`${cls} hover:bg-white/[0.03]`}>{body}</Link> : <div className={cls}>{body}</div>;
}

function Ask() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const ask = async (question) => {
    if (!question.trim()) return;
    setBusy(true);
    try { setRes((await api.post("/dashboard/ask", { question })).data); } catch (e) { setRes({ answer: errorText(e), confident: false }); } finally { setBusy(false); }
  };
  return (
    <section className="card card-glow p-4" aria-label="Ask about the business">
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex items-center gap-2">
        <Sparkles size={18} className="shrink-0 text-jb" aria-hidden />
        <label htmlFor="ask" className="sr-only">Ask a question</label>
        <input id="ask" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask: Which orders are late? How much is in open quotations?"
          className="min-w-0 flex-1 bg-transparent py-2 text-sm text-white placeholder:text-white/35 focus:outline-none" />
        <button type="submit" disabled={busy} aria-label="Ask" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb text-black transition hover:bg-jb-soft disabled:opacity-50">
          <ArrowRight size={16} />
        </button>
      </form>
      <div className="mt-2 flex flex-wrap gap-2">
        {["Which orders are late?", "Open quotations", "Low stock", "Sales this month"].map((s) => (
          <button key={s} type="button" onClick={() => { setQ(s); ask(s); }} className="rounded-full bg-white/5 px-3 py-1 text-xs text-white/60 hover:bg-white/10 hover:text-white">{s}</button>
        ))}
      </div>
      {res && <p role="status" className="mt-3 rounded-xl bg-black/30 p-3 text-sm leading-relaxed text-white/85">{res.answer}</p>}
    </section>
  );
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
          return <li key={r.id}>{link && to ? <Link to={to} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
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

export default function Dashboard() {
  const { data: d, error } = useApi("/dashboard");
  const { can } = useAuth();
  if (error) return <div role="alert" className="card p-6 text-sm text-white/70">{error}</div>;
  if (!d) return <div className="grid animate-pulse gap-4 md:grid-cols-5" aria-busy="true">{[...Array(5)].map((_, i) => <div key={i} className="h-28 rounded-card bg-ink-800" />)}</div>;
  const cur = d.sales_by_month.at(-1)?.month;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h1 className="text-2xl font-bold tracking-tight">CEO dashboard</h1>
        <p className="text-xs text-white/40">Live figures in PHP at the latest BSP rate · {fmtDateTime(d.as_of)}</p>
      </div>
      <Ask />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">{d.kpis.map((k) => <Kpi key={k.key} k={k} />)}</div>
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
        <section className="card p-5" aria-label="Sales by month">
          <h2 className="card-title">Sales by month</h2>
          <p className="card-sub">Customer orders booked, last 12 months</p>
          <div className="mt-4 h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={d.sales_by_month} margin={{ top: 8, right: 0, left: -4, bottom: 0 }} barCategoryGap="22%">
                <XAxis dataKey="month" tickFormatter={monthLabel} axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.45)", fontSize: 11 }} />
                <YAxis axisLine={false} tickLine={false} width={64} tickFormatter={php} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 11 }} />
                <Tooltip cursor={false} content={<Tip />} />
                <Bar dataKey="php_minor" radius={[6, 6, 6, 6]}>
                  {d.sales_by_month.map((m) => <Cell key={m.month} fill={m.month === cur ? "#1F99DD" : "rgba(255,255,255,0.16)"} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="card p-5" aria-label="Deliveries">
          <h2 className="card-title">Deliveries</h2>
          <p className="card-sub">{d.deliveries.late} late · {d.deliveries.due_14} due in 14 days · {d.deliveries.awaiting_stock} waiting for stock
            {d.deliveries.on_time_pct_90d != null && ` · ${d.deliveries.on_time_pct_90d}% on time (90 days)`}</p>
          <ul className="mt-3 divide-y divide-white/[0.05] text-sm">
            {d.deliveries.items.map((o) => {
              const row = <><span className="min-w-0 flex-1 truncate">{o.customer}</span><Status value={o.status} />
                <span className={`w-24 text-right text-xs ${o.late ? "text-rose-300" : "text-white/50"}`}>{o.committed_date}</span></>;
              return <li key={o.id}>{can("logistics") ? <Link to={`/logistics/orders/${o.id}`} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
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
              const row = <><span className="min-w-0 flex-1 truncate">{q.customer}</span><Status value={q.status} /><span className="w-32 text-right tabular-nums">{fmtMoney(q.total_minor, q.currency)}</span></>;
              return <li key={q.id}>{can("sales") ? <Link to={`/sales/quotations/${q.id}`} className="flex items-center gap-2 py-2 hover:text-white">{row}</Link> : <div className="flex items-center gap-2 py-2">{row}</div>}</li>;
            })}
          </ul>
        </section>
        <section className="card p-5" aria-label="Inventory">
          <h2 className="card-title">Inventory and purchasing</h2>
          <p className="card-sub">{php(d.inventory.value_minor)} at cost · {d.purchase_orders.open} open POs ({php(d.purchase_orders.value_minor)}), {d.purchase_orders.late} overdue</p>
          <ul className="mt-3 space-y-2 text-sm">
            {d.inventory.locations.map((l) => (
              <li key={l.location} className="flex items-center gap-3">
                <span className="w-20 text-white/70">{l.location}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
                  <div className="h-full rounded-full bg-jb" style={{ width: `${Math.max(3, (l.value_php_minor / Math.max(...d.inventory.locations.map((x) => x.value_php_minor), 1)) * 100)}%` }} />
                </div>
                <span className="w-24 text-right tabular-nums text-white/70">{php(l.value_php_minor)}</span>
                {l.low > 0 ? <Badge tone="amber">{l.low} low</Badge> : <span className="w-12" />}
              </li>
            ))}
          </ul>
        </section>
      </div>
      <ServiceToday d={d} />
    </div>
  );
}
