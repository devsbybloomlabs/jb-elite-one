/**
 * CEO dashboard, Simplified view (P14B): one calm page. Today's few numbers, a short plain-language account of what is
 * going on, and at most three things that need you, each with a link. Everything comes from `GET /dashboard/simple`,
 * built from the same records as the full dashboard.
 */
import { Link } from "react-router-dom";
import { ArrowRight, CircleCheck } from "lucide-react";
import { useApi } from "@/lib/useApi";
import InfoTip from "@/components/ui/InfoTip";
import { php } from "./util";
import { useSpotlight } from "@/components/ui/motion/Spotlight";
import CountUp from "@/components/ui/motion/CountUp";

const dayName = (iso) => new Intl.DateTimeFormat("en-PH", { weekday: "long", day: "numeric", month: "long" }).format(new Date(`${iso}T00:00:00`));

function Figure({ n }) {
  const spot = useSpotlight();  // dark mode: a soft light follows the pointer
  const body = (
    <>
      <span className={`block text-[28px] font-bold leading-none tracking-tight tabular-nums sm:text-[34px] ${n.tone === "red" ? "text-rose-300" : "text-white"}`}>
        {n.count == null ? <><span className="mr-1 text-[15px] font-semibold text-white/50">PHP</span><CountUp className="whitespace-nowrap" value={php(n.value_minor).replace("PHP ", "")} /></> : <CountUp value={n.count} />}
      </span>
      <span className="mt-2 block pr-5 text-[13px] leading-snug text-white/75 sm:text-[14px]">{n.label}</span>
      <span className="absolute right-2 top-2"><InfoTip label={n.label} size={12} /></span>
      <span className="mt-0.5 block text-[13px] leading-snug text-white/50">{n.sub}</span>
    </>
  );
  return n.link ? <Link to={n.link} {...spot} className="jb-spotlight relative block min-w-0 rounded-2xl bg-ink-800 p-3.5 transition hover:bg-ink-700 active:scale-[0.98]">{body}</Link> : <div {...spot} className="jb-spotlight relative min-w-0 rounded-2xl bg-ink-800 p-3.5">{body}</div>;
}

export default function Simple({ onShowFull }) {
  const { data: d, error } = useApi("/dashboard/simple");
  if (error) return <div role="alert" className="card p-6 text-sm text-white/70">{error}</div>;
  if (!d) return <div className="grid animate-pulse gap-4 md:grid-cols-4" aria-busy="true">{[...Array(4)].map((_, i) => <div key={i} className="h-24 rounded-card bg-ink-800" />)}</div>;
  return (
    <div className="space-y-5 sm:space-y-8" data-testid="ceo-simple">
      <p className="text-[15px] leading-snug text-white/60">{dayName(d.date)}. A calm look at today.</p>
      <section aria-label="Today's numbers">
        <ul className="grid grid-cols-2 gap-2.5 sm:gap-3 md:grid-cols-3 lg:grid-cols-5">
          {d.numbers.map((n) => <li key={n.key} className="flex min-w-0 flex-col max-md:[&:last-child:nth-child(odd)]:col-span-2 [&>*]:flex-1"><Figure n={n} /></li>)}
        </ul>
      </section>
      <section aria-label="What is going on" className="card p-5">
        <h2 className="card-title">What is going on</h2>
        <ul className="mt-3 space-y-2 text-[15px] leading-snug text-white/85">
          {d.summary.map((line) => <li key={line}>{line}</li>)}
        </ul>
      </section>
      <section aria-label="What needs you" className="card p-5">
        <h2 className="card-title">What needs you</h2>
        {d.all_clear ? (
          <p className="mt-3 flex items-center gap-2 text-[15px] text-white/80"><CircleCheck size={18} className="text-emerald-400" aria-hidden /> Nothing is waiting on you right now.</p>
        ) : (
          <ol className="mt-3 divide-y divide-white/[0.06]">
            {d.actions.map((a, i) => (
              <li key={a.title}>
                <Link to={a.link} className="group -mx-2 flex min-h-14 items-start gap-3 rounded-xl px-2 py-3 transition active:bg-white/[0.06]">
                  <span aria-hidden className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-jb text-[13px] font-bold text-black">{i + 1}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-semibold text-white">{a.title}</span>
                    <span className="block text-[14px] text-white/60">{a.detail}</span>
                  </span>
                  <ArrowRight size={16} className="mt-1 shrink-0 text-white/40 transition group-hover:translate-x-0.5 group-hover:text-white" aria-hidden />
                </Link>
              </li>
            ))}
          </ol>
        )}
      </section>
      <button type="button" onClick={onShowFull} className="inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline">Show the full dashboard with charts and filters</button>
    </div>
  );
}
