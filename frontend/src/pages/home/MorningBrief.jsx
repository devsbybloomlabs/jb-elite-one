/**
 * The AI morning brief (P18B): a calm card at the top of Home with today's plan in a few lines, the records behind it,
 * and one suggested first step. Built on the server from real visits, jobs, tasks, approvals and deals; cached per day.
 * "Refresh" rebuilds it, the cross hides it until tomorrow.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Sparkles, X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";

const hideKey = (uid, date) => `jb_brief_hidden:${uid}:${date}`;

export default function MorningBrief({ className = "" }) {
  const { user } = useAuth();
  const [brief, setBrief] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hidden, setHidden] = useState(false);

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
          <h2 className="text-[17px] font-bold leading-tight tracking-tight text-white">{brief.greeting}</h2>
          <p className="mt-1 text-[15px] leading-snug text-white/75">{brief.summary}</p>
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
      {brief.highlights?.length > 0 && (
        <ul className="mt-2 grid gap-0.5 pl-11">
          {brief.highlights.slice(0, 4).map((h) => (
            <li key={`${h.kind}-${h.text}`}>
              <Link to={h.link} className="block truncate rounded-lg py-1 text-[14px] text-white/65 transition hover:text-white">{h.text}</Link>
            </li>
          ))}
        </ul>
      )}
      {brief.first_action && (
        <Link to={brief.first_action.link}
              className="mt-3 flex min-h-11 items-center rounded-full bg-white/[0.07] px-4 text-[14px] font-semibold text-white transition hover:bg-white/[0.11] active:scale-[0.99]">
          <span className="mr-2 text-jb-soft">First step</span><span className="min-w-0 truncate">{brief.first_action.text}</span>
        </Link>
      )}
    </section>
  );
}
