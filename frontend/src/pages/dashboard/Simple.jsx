/**
 * CEO dashboard, Simplified view (P14B): one calm page. Today's few numbers, a short plain-language account of what is
 * going on, and at most three things that need you, each with a link. Everything comes from `GET /dashboard/simple`,
 * built from the same records as the full dashboard. P21: the numbers and "What needs you" are the shared first-screen
 * kit in components/today, so every role's first screen looks and reads the same.
 */
import { useApi } from "@/lib/useApi";
import { FigureRow, NeedsYou, dayName } from "@/components/today";

export default function Simple({ onShowFull }) {
  const { data: d, error } = useApi("/dashboard/simple");
  if (error) return <div role="alert" className="card p-6 text-sm text-white/70">{error}</div>;
  if (!d) return <div className="grid animate-pulse gap-4 md:grid-cols-4" aria-busy="true">{[...Array(4)].map((_, i) => <div key={i} className="h-24 rounded-card bg-ink-800" />)}</div>;
  return (
    <div className="space-y-5 sm:space-y-8" data-testid="ceo-simple">
      <p className="text-[15px] leading-snug text-white/60">{dayName(d.date)}. A calm look at today.</p>
      <FigureRow figures={d.numbers} />
      <section aria-label="What is going on" className="card p-5">
        <h2 className="card-title">What is going on</h2>
        <ul className="mt-3 space-y-2 text-[15px] leading-snug text-white/85">
          {d.summary.map((line) => <li key={line}>{line}</li>)}
        </ul>
      </section>
      <NeedsYou items={d.all_clear ? [] : d.actions} />
      <button type="button" onClick={onShowFull} className="inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline">Show the full dashboard with charts and filters</button>
    </div>
  );
}
