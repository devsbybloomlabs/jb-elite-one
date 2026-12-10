/**
 * A titled card of rows on a first screen (P21 "list" sections): today's visits, deals waiting on a next step, the
 * team's workload. Each row links to the one record; a badge marks what is late or blocked. A Spotlight Card (Full only).
 */
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import InfoTip from "@/components/ui/InfoTip";
import SpotlightCard from "@/components/ui/motion/SpotlightCard";

const BADGE = { red: "bg-rose-500/15 text-rose-300", amber: "bg-amber-500/15 text-amber-300", green: "bg-emerald-500/15 text-emerald-300", blue: "bg-jb/15 text-jb-soft" };

export function TodayList({ s }) {
  const items = s.items || [];
  return (
    <SpotlightCard as="section" aria-label={s.label} className="card p-5" data-testid={`today-list-${s.key}`}>
      <div className="flex items-center gap-1.5">
        <h2 className="card-title">{s.label}</h2>
        <InfoTip label={s.label} size={12} />
      </div>
      {!items.length ? (
        <p className="mt-3 text-[15px] text-white/60">{s.empty || "Nothing here today."}</p>
      ) : (
        <ul className="mt-2 divide-y divide-white/[0.06]">
          {items.map((it) => {
            const body = (
              <>
                {it.meta && <span className="w-16 shrink-0 pt-0.5 text-[13px] tabular-nums text-white/50">{it.meta}</span>}
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 block text-[15px] font-semibold text-white">{it.title}</span>
                  {it.detail && <span className="line-clamp-2 block text-[14px] text-white/60">{it.detail}</span>}
                </span>
                {it.badge && <span className={`mt-0.5 shrink-0 rounded-full px-2 py-0.5 text-[12px] font-semibold ${BADGE[it.tone] || BADGE.blue}`}>{it.badge}</span>}
                {it.link && <ChevronRight size={16} className="mt-1 shrink-0 text-white/30" aria-hidden />}
              </>
            );
            return (
              <li key={it.key}>
                {it.link
                  ? <Link to={it.link} className="-mx-2 flex min-h-12 items-start gap-3 rounded-xl px-2 py-3 transition hover:bg-white/[0.04] active:bg-white/[0.06]">{body}</Link>
                  : <div className="flex min-h-12 items-start gap-3 py-3">{body}</div>}
              </li>
            );
          })}
        </ul>
      )}
      {s.more_link && <Link to={s.more_link} className="mt-2 inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline">{s.more_label || "See all"}</Link>}
    </SpotlightCard>
  );
}

export function TodayLists({ lists }) {
  if (!lists?.length) return null;
  return <div className="grid gap-4 lg:grid-cols-2">{lists.map((s) => <TodayList key={s.key} s={s} />)}</div>;
}
