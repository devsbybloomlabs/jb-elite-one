/**
 * "What needs you" (P21): at most three items, each a link to the one record or a list filtered to exactly it.
 * Shared by every first screen and the CEO's Simplified view. A Spotlight Card: at Full a soft light follows the mouse.
 */
import { Link } from "react-router-dom";
import { ArrowRight, CircleCheck } from "lucide-react";
import SpotlightCard from "@/components/ui/motion/SpotlightCard";

export default function NeedsYou({ items, title = "What needs you", empty = "Nothing is waiting on you right now.", more = 0, moreLink }) {
  return (
    <SpotlightCard as="section" aria-label={title} className="card p-5" data-testid="needs-you">
      <h2 className="card-title">{title}</h2>
      {!items?.length ? (
        <p className="mt-3 flex items-center gap-2 text-[15px] text-white/80"><CircleCheck size={18} className="text-emerald-400" aria-hidden /> {empty}</p>
      ) : (
        <ol className="mt-3 divide-y divide-white/[0.06]">
          {items.map((a, i) => (
            <li key={a.key || a.title}>
              <Link to={a.link} className="group -mx-2 flex min-h-14 items-start gap-3 rounded-xl px-2 py-3 transition active:bg-white/[0.06]">
                <span aria-hidden className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-jb text-[13px] font-bold text-black">{i + 1}</span>
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 block text-[15px] font-semibold text-white">{a.title}</span>
                  {a.detail && <span className="line-clamp-2 block text-[14px] text-white/60">{a.detail}</span>}
                </span>
                <ArrowRight size={16} className="mt-1 shrink-0 text-white/40 transition group-hover:translate-x-0.5 group-hover:text-white" aria-hidden />
              </Link>
            </li>
          ))}
        </ol>
      )}
      {more > 0 && moreLink && <Link to={moreLink} className="mt-2 inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline">{more} more</Link>}
    </SpotlightCard>
  );
}
