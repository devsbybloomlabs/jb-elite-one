/**
 * The AI morning brief (P18B): a calm card at the top of Home with today's plan in a few lines, the records behind it,
 * and one suggested first step. Built on the server from real visits, jobs, tasks, approvals and deals; cached per day.
 * "Refresh" rebuilds it, the cross hides it until tomorrow.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, RefreshCw, Sparkles, X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import TextGenerate from "@/components/ui/motion/TextGenerate";
import AnimatedList from "@/components/ui/motion/AnimatedList";

const hideKey = (uid, date) => `jb_brief_hidden:${uid}:${date}`;

export default function MorningBrief({ className = "" }) {
  const { user } = useAuth();
  const [brief, setBrief] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [more, setMore] = useState(false);

  const load = useCallback(async (refresh = false) => {
    setBusy(true);
    try {
      const { data } = await api.get("/activity/brief", { params: refresh ? { refresh: true } : undefined });
      setBrief(data);
      try { setHidden(localStorage.getItem(hideKey(user?.id, data.date)) === "1" && !refresh); } catch { /* private mode */ }
    } catch { /* the brief is a nicety; Home works without it */ } finally { setBusy(false); }
  }, [user?.id]);

  useEffect(() => { if (user?.id) load(); }, [user?.id, load]);

  if (!brief || hidden) return null;
  const hide = () => { try { localStorage.setItem(hideKey(user?.id, brief.date), "1"); } catch { /* private mode */ } setHidden(true); };

  return (
    <section aria-label="Your morning brief" data-testid="morning-brief" className={`rounded-[20px] bg-ink-800 p-4 ${className}`}>
      <div className="flex items-start gap-3">
        <span aria-hidden className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-jb/15 text-jb-soft"><Sparkles size={16} /></span>
        <div className="min-w-0 flex-1">
          <h2 className="pt-1.5 text-[17px] font-bold leading-tight tracking-tight text-white">Your brief for today</h2>
        </div>
        <div className="-mr-1.5 -mt-1.5 flex shrink-0">
          <button type="button" onClick={() => load(true)} disabled={busy} aria-label="Refresh the brief" title="Refresh"
                  className="grid h-11 w-11 place-items-center rounded-full text-white/50 transition hover:text-white active:scale-95 disabled:opacity-50">
            <RefreshCw size={16} className={busy ? "animate-spin motion-reduce:animate-none" : ""} />
          </button>
          <button type="button" onClick={hide} aria-label="Hide the brief for today" title="Hide for today"
                  className="grid h-11 w-11 place-items-center rounded-full text-white/50 transition hover:text-white active:scale-95">
            <X size={16} />
          </button>
        </div>
      </div>
      <p className="mt-1 pl-11 text-[15px] leading-snug text-white/75"><TextGenerate key={brief.summary} text={brief.summary} /></p>
      {(() => {
        const hl = brief.highlights || [];
        const shown = more ? hl : hl.slice(0, 3);
        return (
          <>
            {shown.length > 0 && (
              // P21 H2: Animated List: the highlights pop in one after another (and the "more" ones when opened)
              <AnimatedList kind="list" aria-label="Brief highlights" maxHeight="none" className="mt-3 gap-1 pl-11" items={shown}
                /* two visits can read the same ("Visit at 01:59: Cavite Test Services"), so the place in the list keeps keys unique */
                getKey={(h, i) => `${i}-${h.kind}-${h.text}`}
                renderItem={(h) => (
                  <Link to={h.link} className="-mx-2 block rounded-xl px-2 py-1.5 text-[14px] leading-snug text-white/70 transition hover:text-white active:bg-white/[0.06]">{h.text}</Link>
                )} />
            )}
            {hl.length > 3 && (
              <button type="button" onClick={() => setMore((m) => !m)} aria-expanded={more}
                      className="ml-9 mt-1 inline-flex min-h-11 items-center gap-1 rounded-full px-3 text-[14px] font-semibold text-jb-soft transition active:bg-white/10">
                {more ? "Less" : `${hl.length - 3} more`}<ChevronDown size={15} aria-hidden className={`transition ${more ? "rotate-180" : ""}`} />
              </button>
            )}
          </>
        );
      })()}
      {brief.first_action && (
        <Link to={brief.first_action.link}
              className="mt-3 block rounded-2xl bg-white/[0.07] px-4 py-3 transition hover:bg-white/[0.11] active:scale-[0.99]">
          <span className="block text-[12px] font-semibold text-jb-soft">First step</span>
          <span className="mt-0.5 line-clamp-2 text-[15px] font-semibold leading-snug text-white">{brief.first_action.text}</span>
        </Link>
      )}
    </section>
  );
}
