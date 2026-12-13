/**
 * Command Deck Full view as four slides (P21 D): Sales, Money, Operations, People. Each slide fits one screen; the long
 * lists live in their modules and every figure links to the list filtered to exactly what it counts (SVC-02). The
 * tiles come from `GET /dashboard/ceo` (`slides`), so the filters apply to every slide.
 *
 * Moving between slides: the tab row, a swipe on phones, the left and right arrow keys on a keyboard (not while typing).
 * The last slide is remembered per person, in this browser and on their saved preferences, like the Simplified or Full
 * choice. Reduced motion: the slide changes without the slide-in.
 *
 * P21 H2: on the first view the slide's blocks rise in one after another (useRiseIn); the tiles are Magic Bento cards
 * (TodayFigure) that count up; a load over 600 ms shows a Lattice Loader over the skeleton.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { useCompanies } from "@/lib/companies";
import { fmtCalendar, fmtMoney, plural } from "@/lib/format";
import { CHART_RESIZE_MS, prefersReducedMotion, useRiseIn } from "@/lib/motion";
import { useChartColors } from "@/lib/theme";
import { tabClass } from "@/lib/tabs";
import useSwipeNav from "@/lib/useSwipeNav";
import TabRow from "@/components/ui/motion/TabRow";
import PageLoad from "@/components/ui/motion/PageLoad";
import { TodayFigure } from "@/components/today";
import { Badge } from "@/components/ui";
import { SkeletonCards } from "@/components/ui/Skeleton";
import { Big, HeadCard, Offices, SeeAll, moduleOf, periodWords } from "./deckParts";
import { filterParams, pctText, php } from "./util";
import ChartTip from "@/components/ui/ChartTip";

export const SLIDE_KEYS = ["sales", "money", "operations", "people"];

/** The last slide, per person: this browser first, then the saved preference. */
function useSlide(keys) {
  const { user } = useAuth();
  const [slide, setState] = useState(() => {
    let v = null;
    try { v = localStorage.getItem(`jb_ceo_slide:${user?.id}`); } catch { /* private mode */ }
    return v || user?.prefs?.ceo_slide || "sales";
  });
  const current = keys.includes(slide) ? slide : keys[0];
  const setSlide = useCallback((v) => {
    setState(v);
    try { localStorage.setItem(`jb_ceo_slide:${user?.id}`, v); } catch { /* private mode */ }
    api.patch("/auth/me/prefs", { ceo_slide: v }).catch(() => {});
  }, [user?.id]);
  return [current, setSlide];
}

const typing = (el) => !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || !!el.closest?.("[role=dialog], [role=listbox], [role=menu]"));

/** One tile: the shared first-screen figure. A money figure spread over several companies shows one link per company,
 *  because Treasury lists work one company at a time. */
function DeckTile({ t }) {
  const { can } = useAuth();
  const ok = (to) => to && can(moduleOf(to));
  if (!t.parts) return <TodayFigure n={{ ...t, link: ok(t.link) ? t.link : null }} />;
  const shown = t.parts.filter((p) => p.value_minor);
  return (
    <div className="flex h-full flex-col rounded-2xl bg-ink-800" data-testid={`deck-parts-${t.key}`}>
      <TodayFigure n={{ ...t, link: null }} />
      <ul className="-mt-1 flex flex-wrap gap-1.5 px-3.5 pb-3" aria-label={`${t.label} by company`}>
        {shown.map((p) => (
          <li key={p.key}>
            {ok(p.link)
              ? <Link to={p.link} className="hit-44 inline-flex items-center gap-1 rounded-full bg-white/[0.06] px-2.5 py-1 text-xs font-semibold text-jb-soft hover:bg-white/10">{p.label} {php(p.value_minor)}</Link>
              : <span className="inline-flex rounded-full bg-white/[0.06] px-2.5 py-1 text-xs text-white/70">{p.label} {php(p.value_minor)}</span>}
          </li>
        ))}
        {!shown.length && <li className="text-xs text-white/45">Nothing in any company</li>}
      </ul>
    </div>
  );
}

function Tiles({ tiles, className = "grid-cols-2 lg:grid-cols-4", wide = [] }) {
  return (
    <ul className={`grid gap-2.5 sm:gap-3 ${className}`}>
      {tiles.map((t) => <li key={t.key} className={`flex min-w-0 flex-col [&>*]:flex-1 ${wide.includes(t.key) ? "max-sm:col-span-2" : ""}`}><DeckTile t={t} /></li>)}
    </ul>
  );
}

const monthLabel = (iso) => fmtCalendar(iso, { month: "short" });

/** Bookings by month (last 12, the live figures): a picture, the numbers are on the tiles. */
function BookingsChart({ months }) {
  const cc = useChartColors();
  const cur = months?.at(-1)?.month;
  return (
    // phones: the bars are a picture of numbers the tiles already give, so the Sales slide leaves them out to fit the screen
    <section className="card min-w-0 p-4 max-sm:hidden" aria-label="Sales by month">
      <h2 className="card-title">Bookings by month</h2>
      <p className="card-sub">Customer orders booked, last 12 months</p>
      <div className="mt-3 h-[150px] sm:h-[190px]">
        {months && <div className="h-full w-full overflow-x-clip"><ResponsiveContainer width="100%" height="100%" debounce={CHART_RESIZE_MS}>
          <BarChart data={months} margin={{ top: 6, right: 0, left: -4, bottom: 0 }} barCategoryGap="22%">
            <XAxis dataKey="month" tickFormatter={monthLabel} axisLine={false} tickLine={false} tick={{ fill: cc.axis, fontSize: 11 }} interval="preserveStartEnd" />
            <YAxis axisLine={false} tickLine={false} width={60} tickFormatter={php} tick={{ fill: cc.axis, fontSize: 11 }} />
            <Tooltip cursor={false} content={<ChartTip title={(p) => fmtCalendar(p[0].payload.month, { month: "long", year: "numeric" })} rows={(p) => [{ value: fmtMoney(p[0].value, "PHP") }]} />} />
            <Bar dataKey="php_minor" radius={[6, 6, 6, 6]} isAnimationActive={!prefersReducedMotion()}>
              {months.map((m) => <Cell key={m.month} fill={m.month === cur ? cc.accent : cc.muted} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer></div>}
      </div>
    </section>
  );
}

function SalesSlide({ data, tiles, months }) {
  const vc = data.performance.visit_conversion, comp = data.performance.competitors;
  const head = data.headline.find((h) => h.key === "bookings");
  const rest = tiles.filter((t) => t.key !== "bookings");
  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-4">
        <div className="col-span-2 min-w-0 lg:col-span-1">{head && <HeadCard h={head} />}</div>
        {rest.map((t) => <div key={t.key} className="flex min-w-0 flex-col [&>*]:flex-1"><DeckTile t={t} /></div>)}
      </div>
      <div className="grid gap-3 lg:grid-cols-[3fr_2fr]">
        <BookingsChart months={months} />
        {vc && (
          <section className="card min-w-0 p-4" aria-label="Visit conversion">
            <h2 className="card-title">From visit to PO</h2>
            <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-4">
              <Big k="Visits" v={vc.visits ?? 0} />
              <Big k="Visit to RFQ" v={pctText(vc.visit_to_rfq_pct)} hint={vc.definitions?.visit_to_rfq_pct} />
              <Big k="RFQ to quote" v={pctText(vc.rfq_to_quote_pct)} hint={vc.definitions?.rfq_to_quote_pct} />
              <Big k="Quoted RFQ to PO" v={pctText(vc.quote_to_po_pct)} hint={vc.definitions?.quote_to_po_pct} />
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-4">
              <SeeAll to="/kpi/funnel" label="See the full funnel" />
              {comp?.units > 0 && <SeeAll to="/intel/competitors" label={`${plural(comp.units, "competitor unit")} at ${plural(comp.accounts, "account")}`} />}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

function MoneySlide({ data, tiles }) {
  const { can } = useAuth();
  const heads = data.headline.filter((h) => ["revenue", "gross_profit", "cash"].includes(h.key));
  const rest = tiles.filter((t) => !["revenue", "gross_profit", "cash"].includes(t.key));
  const fa = data.filters_applied;
  const rows = data.performance.by_company || [];
  return (
    <div className="grid gap-3">
      {/* phones: revenue and gross profit side by side, cash across, so the slide is one screen shorter */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3">
        {heads.map((h, i) => <div key={h.key} className={`min-w-0 [&>*]:h-full ${i === 2 ? "max-sm:col-span-2" : ""}`}><HeadCard h={h} index={i} /></div>)}
      </div>
      {/* receivables carries a chip per company, so on phones it takes the full width */}
      <Tiles tiles={rest} className="grid-flow-row-dense grid-cols-2 sm:grid-cols-3" wide={["receivables"]} />
      <section className="card min-w-0 p-4 max-sm:hidden" aria-label="Country and company performance">
        <h2 className="card-title">By company</h2>
        <div className="mt-1 overflow-x-auto">
          <table className="w-full min-w-[420px] text-sm">
            <thead><tr className="text-left text-xs text-white/55"><th className="py-1 font-normal">Company</th><th className="font-normal">Country</th>
              <th className="text-right font-normal">Bookings</th><th className="text-right font-normal">Revenue</th><th className="text-right font-normal">Gross profit</th></tr></thead>
            <tbody>{rows.map((c) => (
              <tr key={c.company_id} className="border-t border-white/[0.05]">
                <td className="py-1">{can("finance") ? <Link className="hover:underline" to={`/finance/statements?kind=pnl&company=${c.company_id}&period=${fa.label}`}>{c.name}</Link> : c.name}</td>
                <td>{c.country}</td>
                <td className="text-right tabular-nums">{php(c.bookings_minor)}</td>
                <td className="text-right tabular-nums">{c.revenue_minor != null ? php(c.revenue_minor) : "n/a"}</td>
                <td className="text-right tabular-nums">{c.gross_profit_minor != null ? php(c.gross_profit_minor) : "n/a"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function OperationsSlide({ data, tiles }) {
  const { can } = useAuth();
  const d = data.operations.delayed_orders, machines = data.performance.machines || [];
  return (
    <div className="grid gap-3">
      {/* nine tiles (the no-approver tile showing) take two rows of five, so the slide still fits the screen */}
      <Tiles tiles={tiles} className={tiles.length > 8 ? "grid-cols-2 lg:grid-cols-5" : "grid-cols-2 lg:grid-cols-4"} />
      <div className="grid gap-3 max-md:hidden md:grid-cols-2">
        <section className="card min-w-0 p-4" aria-label="Delayed orders">
          <h2 className="card-title">Delayed orders ({d.count})</h2>
          <ul className="mt-1 divide-y divide-white/[0.05] text-sm">
            {d.items.slice(0, 4).map((o) => {
              const row = <><span className="shrink-0 font-mono text-xs text-white/50">{o.number}</span><span className="min-w-0 flex-1 truncate">{o.customer}</span>
                <span className="shrink-0 text-xs text-rose-300">{o.days_late > 0 ? `${plural(o.days_late, "day")} late` : "Supplier ETA late"}</span></>;
              return <li key={o.id}>{can("logistics") ? <Link to={o.link} className="flex min-h-11 items-center gap-2 hover:text-white">{row}</Link> : <div className="flex min-h-11 items-center gap-2">{row}</div>}</li>;
            })}
            {!d.items.length && <li className="py-3 text-white/45">No delayed orders.</li>}
          </ul>
        </section>
        <section className="card min-w-0 p-4" aria-label="Machines at risk">
          <h2 className="card-title">Machines at risk</h2>
          <ul className="mt-1 divide-y divide-white/[0.05] text-sm">
            {machines.slice(0, 4).map((m) => (
              <li key={m.serial_no} className="flex min-h-11 items-center justify-between gap-3">
                {can("service") ? <Link to={m.link} className="min-w-0 truncate hover:underline">{m.serial_no} · {m.customer_name}</Link> : <span className="min-w-0 truncate">{m.serial_no} · {m.customer_name}</span>}
                <Badge tone={m.risk === "high" ? "red" : "amber"}>{m.risk}</Badge>
              </li>
            ))}
            {!machines.length && <li className="py-3 text-white/45">No machines flagged.</li>}
          </ul>
        </section>
      </div>
    </div>
  );
}

const hours = (v) => {
  if (v == null) return "n/a";
  if (v < 1 / 60) return "under 1 min";
  return v < 1 ? `${Math.round(v * 60)} min` : `${Math.round(v * 10) / 10} h`;
};

function PeopleSlide({ data, tiles }) {
  const p = data.performance, svc = p.service;
  const reps = (p.kpis?.top_reps || []).slice(0, 4), engineers = (p.engineers || []).slice(0, 4);  // phones show three of each (the rest are a tap away), so the slide stays close to one screen
  return (
    <div className="grid gap-3">
      <Tiles tiles={tiles} />
      <div className="grid gap-3 lg:grid-cols-3">
        {reps.length > 0 && (
          <section className="card min-w-0 p-4" aria-label="Top reps">
            <h2 className="card-title">Top reps</h2>
            <ol className="mt-1 text-sm max-sm:[&>li:nth-child(n+4)]:hidden">{reps.map((r) => (
              <li key={r.key} className="flex min-h-10 items-center justify-between gap-3">
                <span className="min-w-0 truncate">{r.label}</span><span className="shrink-0 tabular-nums text-white/70">{php(r.po_php_minor)}</span>
              </li>))}
            </ol>
            <SeeAll to="/kpi/people" label="See everyone" />
          </section>
        )}
        {engineers.length > 0 && (
          <section className="card min-w-0 p-4" aria-label="Engineer performance">
            <h2 className="card-title">Engineers</h2>
            <ol className="mt-1 text-sm max-sm:[&>li:nth-child(n+4)]:hidden">{engineers.map((e) => (
              <li key={e.user_id} className="flex min-h-10 items-center justify-between gap-3">
                <span className="min-w-0 truncate">{e.name}</span>
                <span className="shrink-0 tabular-nums text-white/70">{plural(e.jobs_completed, "job")} · {pctText(e.first_time_fix_pct)} fixed first time</span>
              </li>))}
            </ol>
            {svc && <p className="mt-1 text-[13px] text-white/55">Average resolution {hours(svc.summary?.resolution_hours)}</p>}
            <SeeAll to="/service/metrics" label="See all engineers" />
          </section>
        )}
        <Offices companies={data.filters_applied.companies} className="max-lg:hidden" />
      </div>
    </div>
  );
}

const SLIDE_VIEW = { sales: SalesSlide, money: MoneySlide, operations: OperationsSlide, people: PeopleSlide };

/** The four slides for the chosen filters, with the tab row and keyboard and swipe moves. */
export default function Deck({ filters, filterButton = null }) {
  const { data, error, loading } = useApi("/dashboard/ceo", filterParams(filters));
  const { data: live } = useApi("/dashboard");
  const companyName = Object.fromEntries(useCompanies().map((c) => [c.value, c.label]));
  const slides = data?.slides || [];
  const keys = slides.map((s) => s.key);
  const [slide, setSlide] = useSlide(keys.length ? keys : SLIDE_KEYS);
  const dir = useRef(0);
  const panel = useRef(null);
  const riseRef = useRiseIn({ selector: ":scope > * > *", deps: [!!data] });  // the first view only
  const go = useCallback((step) => {
    const i = keys.indexOf(slide);
    const next = keys[Math.min(keys.length - 1, Math.max(0, i + step))];
    if (next && next !== slide) { dir.current = step; setSlide(next); }
  }, [keys, slide, setSlide]);
  const pick = (k) => { dir.current = keys.indexOf(k) > keys.indexOf(slide) ? 1 : -1; setSlide(k); };

  // arrow keys move between slides, except while typing or inside a menu or dialog
  useEffect(() => {
    const onKey = (e) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || typing(e.target)) return;
      if (document.body.dataset.jbLock) return;  // an overlay is open
      if (e.key === "ArrowRight") { go(1); e.preventDefault(); } else if (e.key === "ArrowLeft") { go(-1); e.preventDefault(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);
  const swipeRef = useSwipeNav({ onNext: () => go(1), onPrev: () => go(-1) });

  // the new slide slides in from the side it came from; reduced motion: it just appears
  useLayoutEffect(() => {
    const el = panel.current;
    if (!el || !dir.current || prefersReducedMotion() || !el.animate) return;
    el.animate([{ transform: `translateX(${dir.current * 28}px)`, opacity: 0 }, { transform: "none", opacity: 1 }],
      { duration: 220, easing: "cubic-bezier(0.22, 1, 0.36, 1)" });
    dir.current = 0;
  }, [slide]);
  // a keyboard user on the tab row stays on the open tab
  useEffect(() => {
    if (document.activeElement?.getAttribute("role") === "tab" && document.activeElement.id?.startsWith("deck-tab-")) {
      document.getElementById(`deck-tab-${slide}`)?.focus();
    }
  }, [slide]);

  if (error) return <div role="alert" className="card p-4 text-sm text-white/70">{error}</div>;
  if (!data) {
    return (
      <div className="relative" aria-busy="true">
        <SkeletonCards count={4} className="sm:grid-cols-2 lg:grid-cols-4" cardClassName="h-32 rounded-card" />
        <PageLoad overlay />
      </div>
    );
  }
  const fa = data.filters_applied;
  const s = slides.find((x) => x.key === slide) || slides[0];
  const View = SLIDE_VIEW[s.key];
  const i = keys.indexOf(s.key);
  const arrow = "hit-44 grid h-9 w-9 place-items-center rounded-full text-white/60 transition hover:bg-white/[0.06] hover:text-white disabled:pointer-events-none disabled:opacity-30";
  return (
    <section aria-label="Command Deck slides" aria-roledescription="carousel" className={`transition-opacity ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
      {/* phones (P21 H2): period, companies and the Filters pill share one line, so a slide starts high on the screen */}
      <div className="mb-1 flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 sm:items-baseline">
        <h2 className="min-w-0 truncate text-sm font-semibold text-white/80">{periodWords(fa.label)} · {fa.companies.length === 1 ? (companyName[fa.companies[0]] || fa.companies[0]) : `${fa.companies.length} companies`}</h2>
        <p className="text-xs text-white/45 max-sm:hidden">Targets are placeholders until the client's targets arrive</p>
        {filterButton}
      </div>
      {fa.notes?.length > 0 && <ul className="mb-2 space-y-0.5 text-xs text-white/50">{fa.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      <div className="flex items-center gap-2">
        <TabRow as="div" role="tablist" aria-label="Slides" className="mb-2 min-w-0 flex-1 sm:mb-3">
          {slides.map((x) => (
            <button key={x.key} type="button" role="tab" id={`deck-tab-${x.key}`} aria-selected={x.key === s.key} aria-controls="deck-panel"
              tabIndex={x.key === s.key ? 0 : -1} data-testid={`deck-tab-${x.key}`} onClick={() => pick(x.key)} className={tabClass(x.key === s.key)}>
              {x.label}
            </button>
          ))}
        </TabRow>
        <div className="mb-3 hidden shrink-0 items-center gap-1 text-xs tabular-nums text-white/50 sm:flex">
          <button type="button" className={arrow} onClick={() => go(-1)} disabled={i <= 0} aria-label="Previous slide"><ChevronLeft size={18} /></button>
          <span aria-live="polite">{i + 1} of {keys.length}</span>
          <button type="button" className={arrow} onClick={() => go(1)} disabled={i >= keys.length - 1} aria-label="Next slide"><ChevronRight size={18} /></button>
        </div>
      </div>
      <div ref={swipeRef}>
        <div ref={panel} id="deck-panel" role="tabpanel" aria-labelledby={`deck-tab-${s.key}`} aria-roledescription="slide"
          aria-label={s.label} data-testid={`deck-slide-${s.key}`} className="touch-pan-y">
          <div ref={riseRef} className="contents"><View data={data} tiles={s.tiles} months={live?.sales_by_month} /></div>
        </div>
      </div>
      <p className="mt-2 text-center text-xs text-white/40 sm:hidden">Swipe for {keys[i + 1] ? slides[i + 1].label : slides[i - 1]?.label}</p>
    </section>
  );
}
