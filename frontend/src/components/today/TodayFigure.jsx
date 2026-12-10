/**
 * One headline number on a first screen (P21). Extracted from the CEO's Simplified view so every role's first screen
 * reads the same: the number, its label with an info tip (glossary by label), one quiet line under it, and a link to
 * the list filtered to exactly what the number counts.
 *
 * P21 H2: each figure is a Magic Bento card (components/ui/motion/MagicBento.jsx) in its own look: at Full on a desktop
 * the edge glows under the pointer and a few motes rise while it is hovered; at Light and Off it is the plain card. The
 * number counts up (CountUp) and the row rises in with the rest of the first screen (useRiseIn in TodayScreen).
 */
import InfoTip from "@/components/ui/InfoTip";
import CountUp from "@/components/ui/motion/CountUp";
import MagicBento, { BentoCard } from "@/components/ui/motion/MagicBento";
import { php } from "@/pages/dashboard/util";

const TONE = { red: "text-rose-300", amber: "text-amber-300" };

export default function TodayFigure({ n }) {
  const body = (
    <>
      <span className={`relative block text-[28px] font-bold leading-none tracking-tight tabular-nums sm:text-[34px] ${TONE[n.tone] || "text-white"}`}>
        {n.display != null
          ? <CountUp value={n.display} />
          : n.count == null
          ? <><span className="mr-1 text-[15px] font-semibold text-white/50">PHP</span><CountUp className="whitespace-nowrap" value={php(n.value_minor).replace("PHP ", "")} /></>
          : <CountUp value={n.count} />}
      </span>
      {/* two lines at most, never cut mid-word ("Waiting for your approv…" at 375 px) */}
      <span className="relative mt-2 line-clamp-2 block pr-5 text-[13px] leading-snug text-white/75 sm:text-[14px]">{n.label}</span>
      <span className="absolute right-2 top-2"><InfoTip label={n.label} size={12} /></span>
      {n.sub && <span className="relative mt-0.5 line-clamp-2 block text-[13px] leading-snug text-white/50">{n.sub}</span>}
    </>
  );
  const cls = "block h-full min-w-0 rounded-2xl bg-ink-800 p-3.5";
  return n.link
    ? <BentoCard plain href={n.link} data-testid={`today-figure-${n.key}`} className={`${cls} transition hover:bg-ink-700 light:hover:bg-panel light:hover:shadow-[0_6px_18px_rgba(15,23,42,0.10)] active:scale-[0.98]`}>{body}</BentoCard>
    : <BentoCard plain as="div" data-testid={`today-figure-${n.key}`} className={cls}>{body}</BentoCard>;
}

export function FigureRow({ figures, label = "Today's numbers" }) {
  if (!figures?.length) return null;
  return (
    <section aria-label={label}>
      <MagicBento as="ul" className="grid-cols-2 gap-2.5 sm:grid-cols-2 sm:gap-3 md:grid-cols-3 lg:grid-cols-5">
        {figures.map((n) => <li key={n.key} className="flex min-w-0 flex-col max-md:[&:last-child:nth-child(odd)]:col-span-2 [&>*]:flex-1"><TodayFigure n={n} /></li>)}
      </MagicBento>
    </section>
  );
}
