/**
 * The lead's intelligent summary (P21 I): this period against the one before, from GET /api/today/summary. A headline,
 * what moved (each a link to the list it counts), what to watch, and the records it is based on. Built from registry
 * facts by a template; a model may only reword the headline.
 *
 * P21 H2: the period is a Rubber Segment (a radio group, arrows move); the card is a Spotlight Card. `period` and
 * `onPeriod` make it controlled (the lead studio drives it from its own period).
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { useApi } from "@/lib/useApi";
import InfoTip from "@/components/ui/InfoTip";
import PageLoad from "@/components/ui/motion/PageLoad";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import SpotlightCard from "@/components/ui/motion/SpotlightCard";

export const PERIODS = [{ value: "day", label: "Today" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }];

function Move({ m }) {
  const Icon = m.delta > 0 ? ArrowUpRight : m.delta < 0 ? ArrowDownRight : Minus;
  const tone = m.good == null ? "text-white/40" : m.good ? "text-emerald-300" : "text-rose-300";
  return (
    <li>
      <Link to={m.link} className="-mx-2 flex min-h-11 items-center gap-3 rounded-xl px-2 py-2 transition hover:bg-white/[0.04]">
        <span className="min-w-0 flex-1 text-[15px] text-white/85">{m.label}</span>
        <span className="text-[17px] font-bold tabular-nums text-white">{m.value}</span>
        <span className={`flex w-16 items-center justify-end gap-0.5 text-[13px] tabular-nums ${tone}`}>
          <Icon size={14} aria-hidden />{m.delta > 0 ? "+" : ""}{m.delta || "same"}
        </span>
      </Link>
    </li>
  );
}

export default function SummaryCard({ initial = "week", period: controlled, onPeriod }) {
  const [own, setOwn] = useState(initial);
  const period = controlled ?? own;
  const setPeriod = (p) => { setOwn(p); onPeriod?.(p); };
  const { data: d, error } = useApi("/today/summary", { period });
  if (error) return null;  // not a lead, or the summary could not be built: the first screen stands without it
  return (
    <SpotlightCard as="section" aria-label="Your summary" className="card p-5" data-testid="today-summary">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5"><h2 className="card-title">Your summary</h2><InfoTip label="Your summary" size={12} /></div>
        <RubberSegment aria-label="Summary period" size="sm" items={PERIODS} value={period} onChange={setPeriod} className="w-full sm:w-auto sm:min-w-[260px]" />
      </div>
      {!d ? <div className="relative mt-4 h-28 rounded-2xl"><div className="h-full animate-pulse rounded-2xl bg-ink-800" aria-busy="true" /><PageLoad overlay /></div> : (
        <>
          <p className="mt-3 text-[17px] font-semibold leading-snug text-white" data-testid="summary-headline">{d.headline}</p>
          <p className="mt-1 text-[13px] text-white/50">{d.now_label[0].toUpperCase() + d.now_label.slice(1)} against {d.prev_label}{d.ai ? ". Worded by JB AI from these numbers." : "."}</p>
          <div className="mt-4 grid gap-5 lg:grid-cols-2">
            <div>
              <h3 className="text-[13px] font-semibold uppercase tracking-wide text-white/50">What moved</h3>
              <ul className="mt-1 divide-y divide-white/[0.06]">{d.moved.map((m) => <Move key={m.key} m={m} />)}</ul>
            </div>
            <div>
              <h3 className="text-[13px] font-semibold uppercase tracking-wide text-white/50">What to watch</h3>
              {d.watch.length
                ? <ul className="mt-2 space-y-2 text-[15px] text-white/85">{d.watch.map((w) => <li key={w} className="flex gap-2"><span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-300" />{w}</li>)}</ul>
                : <p className="mt-2 text-[15px] text-white/60">Nothing stands out.</p>}
              {!!d.sources?.length && (
                <details className="mt-4 text-[13px] text-white/60">
                  <summary className="min-h-11 cursor-pointer py-2 font-semibold text-jb-soft">Based on {d.sources.length} records</summary>
                  <ul className="space-y-1">{d.sources.map((s) => <li key={`${s.type}:${s.id}`}><Link to={s.link} className="hover:text-white hover:underline">{s.label}</Link></li>)}</ul>
                </details>
              )}
            </div>
          </div>
        </>
      )}
    </SpotlightCard>
  );
}
