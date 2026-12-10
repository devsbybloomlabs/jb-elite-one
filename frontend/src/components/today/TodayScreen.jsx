/**
 * A role's first screen (P21): today's few numbers, at most three things that need you, shortcuts, then the role's
 * cards (lists). Everything
 * comes from `GET /api/today` (the section registry), so the numbers match Command Deck and Scoreboard.
 *
 * P21 H2: when the data lands the blocks rise in one after another (useRiseIn, once; a live reload does not replay it),
 * the figures are Magic Bento cards that count up, and the cards are Spotlight Cards. A load over 600 ms shows a
 * Lattice Loader over the skeleton. All of it follows Motion and effects (lib/effects.js).
 */
import { useApi } from "@/lib/useApi";
import { useLive } from "@/lib/live";
import { useRiseIn } from "@/lib/motion";
import PageLoad from "@/components/ui/motion/PageLoad";
import { FigureRow } from "./TodayFigure";
import NeedsYou from "./NeedsYou";
import Shortcuts from "./Shortcuts";
import { TodayLists } from "./TodayList";

export const dayName = (iso) => new Intl.DateTimeFormat("en-PH", { weekday: "long", day: "numeric", month: "long" }).format(new Date(`${iso}T00:00:00`));

export function TodaySkeleton() {
  return (
    <div className="relative space-y-5" aria-busy="true" data-testid="today-loading">
      <div className="grid animate-pulse grid-cols-2 gap-3 md:grid-cols-4">{[...Array(4)].map((_, i) => <div key={i} className="h-24 rounded-2xl bg-ink-800" />)}</div>
      <div className="h-40 animate-pulse rounded-card bg-ink-800" />
      <PageLoad overlay />
    </div>
  );
}

export default function TodayScreen({ path = "/today", intro, children, before, header, live = ["approval", "task", "visit"] }) {
  const { data: d, error, reload } = useApi(path);
  useLive(live, () => reload?.());
  const riseRef = useRiseIn({ selector: ":scope > *", deps: [!!d] });  // the first view only
  if (error) return <div role="alert" className="card p-6 text-sm text-white/70">{error}</div>;
  if (!d) return <TodaySkeleton />;
  return (
    <div ref={riseRef} className="space-y-5 sm:space-y-8" data-testid="today-screen">
      {header?.(d)}
      <p className="text-[15px] leading-snug text-white/60">{intro ?? `${dayName(d.date)}.${d.intro ? ` ${d.intro}` : ""}`}</p>
      {before}
      <FigureRow figures={d.figures} />
      <NeedsYou items={d.needs} more={Math.max(0, (d.needs_total || 0) - (d.needs?.length || 0))} moreLink={d.needs_more_link === undefined ? "/approvals" : d.needs_more_link} />
      <Shortcuts items={d.shortcuts} />
      <TodayLists lists={d.lists} />
      {children}
    </div>
  );
}
