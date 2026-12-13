/**
 * Shared pieces of the Command Deck Full view (CEO-02..05): the filter bar, the headline cards against target and
 * forecast, the offices map and the big figure. P21 D: the view itself is four slides, laid out in Deck.jsx.
 */
import { lazy, Suspense, useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { Link } from "react-router-dom";
import { useRiseSelf } from "@/lib/motion";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { fmtMonth, localToday } from "@/lib/format";
import { Badge, Button, Input, Select } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { label as nice } from "@/components/biz";
import { php } from "./util";
import InfoTip from "@/components/ui/InfoTip";
import { useSpotlight } from "@/components/ui/motion/Spotlight";
import CountUp from "@/components/ui/motion/CountUp";
import RouteFallback from "@/components/ui/RouteFallback";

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

/** The offices on a dotted map with lines drawing in from head office (World Map); compact for the People slide. */
export function Offices({ companies, className = "" }) {
  const shown = OFFICES.filter((o) => !companies?.length || companies.includes(o.company));
  return (
    <section className={`card p-4 ${className}`} aria-label="Our offices">
      <h2 className="card-title">Our offices</h2>
      <div className="mx-auto mt-2 aspect-[800/434] w-full max-w-[420px]">
        {/* the fallback stays inside the map box, so the slide does not grow while the map loads */}
        <Suspense fallback={<div className="h-full w-full overflow-hidden"><RouteFallback rows={3} /></div>}>
          <WorldMap places={shown} links={shown.filter((o) => o.key !== "PH").map((o) => ["PH", o.key])} />
        </Suspense>
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
        {shown.map((o) => (
          <li key={o.key} className="flex items-center gap-1.5 text-white/75">
            <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-jb" />{o.name}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The module a link opens ("/logistics?late=1" -> "logistics"), for the access check before linking. */
export const moduleOf = (to) => (to || "").split("?")[0].split("/")[1];

/** CEO-02: a headline figure against its target (or floor) and the AI forecast; the label opens the list it adds up. */
export function HeadCard({ h, index = 0 }) {
  const riseRef = useRiseSelf(index);
  const { can } = useAuth();
  const link = h.link && can(moduleOf(h.link)) ? h.link : null;  // SVC-02: the figure opens its records
  const floor = h.target_kind === "floor";
  const ratio = h.target_minor ? Math.min(1, Math.max(0, h.value_minor / h.target_minor)) : null;
  const spot = useSpotlight();  // a soft JB blue light under the pointer, dark mode only
  return (
    <div ref={riseRef} className="card jb-spotlight relative p-4" data-testid={`headline-${h.key}`} data-metric="" {...spot}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="flex items-center gap-1 text-[13px] text-white/60">{link ? <Link to={link} className="after:absolute after:inset-0 hover:underline">{h.label}</Link> : h.label}<span className="relative z-10"><InfoTip label={h.label} size={12} /></span></p>
        {/* a cash floor is a line not to cross, not a goal: "+3036% vs floor" said nothing, above or below does */}
        {h.delta_pct != null && (floor
          ? <Badge tone={h.delta_pct >= 0 ? "green" : "amber"}>{h.delta_pct >= 0 ? "Above floor" : "Below floor"}</Badge>
          : <Badge tone={h.delta_pct >= 0 ? "green" : "amber"}>{h.delta_pct >= 0 ? "+" : ""}{h.delta_pct}% vs target</Badge>)}
      </div>
      <p className="mt-1.5 text-2xl font-bold tabular-nums"><CountUp value={php(h.value_minor)} /></p>
      {ratio != null && !floor && (
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/[0.06]" aria-hidden>
          <div className="jb-bar-grow h-full rounded-full bg-jb" style={{ width: `${Math.max(2, ratio * 100)}%` }} />
        </div>
      )}
      <dl className="mt-2 grid grid-cols-2 gap-x-2 text-xs">
        <dt className="text-white/50">{floor ? "Floor" : "Target"}</dt>
        <dd className="text-right tabular-nums text-white/75">{h.target_minor != null ? php(h.target_minor) : "not set"}</dd>
        <dt className="text-white/50">{h.key === "cash" ? "Period end" : "AI forecast"}</dt>
        <dd className="text-right tabular-nums text-white/75">{h.forecast_minor != null ? php(h.forecast_minor) : "n/a"}</dd>
        {h.margin_pct != null && <><dt className="text-white/50">Margin</dt><dd className="text-right tabular-nums text-white/75">{h.margin_pct}%</dd></>}
      </dl>
    </div>
  );
}

/** A rate or count with its label and "i" (conversion, engineers): large value, label under it. */
export function Big({ k, v, hint, tone }) {
  return (
    <div className="min-w-0" data-metric="">
      <p className={`text-[24px] font-bold leading-none tracking-tight tabular-nums sm:text-[28px] ${tone || "text-white"}`} data-testid="perf-value">{v}</p>
      <p className="mt-1.5 flex items-start gap-1 text-[13px] leading-snug text-white/65"><span className="line-clamp-2">{k}</span><InfoTip label={k} text={hint} size={12} /></p>
    </div>
  );
}

/** A "See all" link to the module that holds the long list, when the person can open it. */
export function SeeAll({ to, label }) {
  const { can } = useAuth();
  return can(moduleOf(to)) ? <Link to={to} className="inline-flex min-h-11 items-center text-[13px] font-semibold text-jb-soft hover:underline">{label}</Link> : null;
}

/** "2026-12" -> "Dec 2026", "2026-Q4" -> "Q4 2026", "2026" stays. */
export const periodWords = (p) => {
  const q = String(p || "").match(/^(\d{4})-Q([1-4])$/);
  if (q) return `Q${q[2]} ${q[1]}`;
  return /^\d{4}-\d{2}$/.test(String(p)) ? fmtMonth(p) : p;
};

export const EMPTY_FILTERS ={ period: "month", start: "", company_id: "", country: "", department: "", supplier: "", product_line: "" };

/** CEO-05: company, country, department, supplier, product line and period. */
function FilterFields({ filters, setFilters, className = "" }) {
  const { data: o } = useApi("/dashboard/ceo/options");
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }));
  const all = (label) => [{ value: "", label }];
  return (
    <div className={`grid grid-cols-2 gap-3 ${className}`}>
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
  );
}

const FILTER_KEYS = ["company_id", "country", "department", "supplier", "product_line"];
const periodName = (p) => (p === "quarter" ? "This quarter" : p === "year" ? "This year" : "This month");

/** The filter bar from the sm breakpoint up; phones get FilterButton beside the slide title instead. */
export function FilterBar({ filters, setFilters }) {
  return (
    <section className="card p-4 max-sm:hidden" aria-label="CEO view filters">
      <FilterFields filters={filters} setFilters={setFilters} className="sm:grid-cols-4 lg:grid-cols-7" />
    </section>
  );
}

/** Phones (P21 H2): the filters fold into one pill that opens a bottom sheet, so every slide starts high on the screen. */
export function FilterButton({ filters, setFilters }) {
  const [open, setOpen] = useState(false);
  const active = FILTER_KEYS.filter((k) => filters[k]).length;
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} data-testid="deck-filters" aria-haspopup="dialog"
              className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-white/[0.08] px-3.5 text-[13px] font-semibold text-white transition active:scale-[0.97] sm:hidden">
        <SlidersHorizontal size={15} aria-hidden /> Filters{active ? ` (${active})` : ""}
        <span className="sr-only">, {periodName(filters.period)}</span>
      </button>
      <AdaptiveSheet open={open} onOpenChange={setOpen} title="Filters" description="Every slide follows these."
        footer={<div className="flex gap-2">
          <Button variant="ghost" className="flex-1" onClick={() => setFilters(EMPTY_FILTERS)}>Clear</Button>
          <Button className="flex-1" onClick={() => setOpen(false)}>Done</Button>
        </div>}>
        <section aria-label="CEO view filters"><FilterFields filters={filters} setFilters={setFilters} /></section>
      </AdaptiveSheet>
    </>
  );
}
