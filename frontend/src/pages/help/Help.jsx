import { useEffect, useLayoutEffect, useState } from "react";
import { openAce } from "@/components/layout/AceLauncher";
import { Link, Route, Routes, useLocation, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, BookOpen, Compass, Rocket, Search, Sparkles } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { openOnboarding } from "@/lib/arrival";
import { useTour } from "@/lib/tour";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Empty, PageHeader } from "@/components/ui";
import { NotFound } from "@/components/layout/RouteNotice";
import Markdown from "@/pages/help/Markdown";
import { SkeletonRows } from "@/components/ui/Skeleton";

const SUGGESTIONS = ["How do I record a customer receipt?", "How do I set up MFA?", "How do I file an expense claim?",
  "How do I check in to a visit?", "How do I approve a leave request?"];

function Cite({ s }) {
  return (
    <Link to={s.link} className="inline-flex max-w-full items-center gap-1 truncate rounded-full bg-jb/15 px-2.5 py-0.5 text-xs text-jb-soft hover:bg-jb/25">
      <BookOpen size={12} aria-hidden />{s.label}
    </Link>
  );
}

/** "Ask how to..." answered from the guides, with the guide sections it used as citations (SUP-04). */
function AskBox() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const ask = async (question) => {
    if (question.trim().length < 2) return;
    setBusy(true);
    try { setRes((await api.post("/help/ask", { question })).data); } catch (e) { setRes({ answer: errorText(e), sources: [] }); } finally { setBusy(false); }
  };
  return (
    <section className="card card-glow p-4" aria-label="Ask the guides">
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="relative flex items-center gap-2">
        <Sparkles size={18} className="shrink-0 text-jb" aria-hidden />
        <label htmlFor="help-ask" className="sr-only">Ask how to do something</label>
        <input id="help-ask" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask how to… e.g. How do I record a customer receipt?"
          className="min-w-0 flex-1 bg-transparent py-2 text-sm text-white placeholder:text-white/45 focus:outline-none" />
        <button type="submit" disabled={busy} aria-label="Ask" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb text-black transition hover:bg-jb-soft disabled:opacity-50">
          <ArrowRight size={16} />
        </button>
      </form>
      <div className="relative mt-2 flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" onClick={() => { setQ(s); ask(s); }} className="rounded-full bg-white/5 px-3 py-1 text-xs text-white/65 hover:bg-white/10 hover:text-white">{s}</button>
        ))}
      </div>
      <p className="relative mt-2 text-xs text-white/50">This searches the guides. To look something up or get work done, <button type="button" onClick={() => openAce(q)} className="hit-44 text-jb-soft hover:underline">ask JB AI</button>.</p>
      {res && (
        <div className="relative mt-3 space-y-3 rounded-xl bg-inset p-3" aria-live="polite">
          <div role="status" aria-label="Answer">
            <p className="whitespace-pre-line text-sm leading-relaxed text-white/85">{res.answer}</p>
            {res.steps?.length > 0 && (
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-white/80">{res.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            )}
          </div>
          {res.sources?.length > 0 && (
            <div role="group" aria-label="Sources">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-white/55">From the guides</h3>
              <ul className="mt-1 flex flex-wrap gap-1.5">{res.sources.map((s) => <li key={s.id} className="max-w-full"><Cite s={s} /></li>)}</ul>
            </div>
          )}
          {res.suggestions?.length > 0 && (
            <p className="text-xs text-white/60">Browse: {res.suggestions.map((g, i) => (
              <span key={g.slug}>{i > 0 && ", "}<Link to={`/help/${g.slug}`} className="text-jb-soft underline underline-offset-2">{g.title}</Link></span>
            ))}</p>
          )}
        </div>
      )}
    </section>
  );
}

function SearchResults({ q }) {
  const [state, setState] = useState({ items: null, error: null });
  useEffect(() => {
    if (q.trim().length < 2) { setState({ items: null, error: null }); return undefined; }
    let live = true;
    const t = setTimeout(() => {
      api.get("/help/search", { params: { q } })
        .then((r) => live && setState({ items: r.data.results, error: null }))
        .catch((e) => live && setState({ items: null, error: errorText(e) }));
    }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [q]);
  if (state.error) return <Alert>{state.error}</Alert>;
  if (!state.items) return null;
  return (
    <section aria-label="Search results" className="card">
      {state.items.length === 0 ? <Empty>No guide section matches “{q}”.</Empty> : (
        <ul className="divide-y divide-white/[0.06]">
          {state.items.map((r) => (
            <li key={`${r.guide}#${r.anchor}`}>
              <Link to={r.link} className="block px-4 py-3 hover:bg-white/[0.03]">
                <span className="text-xs text-white/55">{r.guide_title}</span>
                <span className="block font-medium text-white">{r.heading}</span>
                <span className="mt-0.5 block text-sm text-white/60">{r.snippet}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function TourLink() {
  const { start } = useTour();
  const [params, setParams] = useSearchParams();
  // /help?welcome=1 (search: "Replay getting started") opens onboarding once, then drops the flag
  useEffect(() => {
    if (params.get("welcome") !== "1") return;
    openOnboarding();
    setParams((p) => { const n = new URLSearchParams(p); n.delete("welcome"); return n; }, { replace: true });
  }, [params, setParams]);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" onClick={openOnboarding} data-testid="help-replay-onboarding"
              className="flex items-center gap-2 rounded-full bg-white/[0.06] px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/[0.1] active:scale-[0.97] light:ring-1 light:ring-black/10">
        <Rocket size={16} aria-hidden /> Replay getting started
      </button>
      <button type="button" onClick={start} className="flex items-center gap-2 rounded-full bg-jb px-4 py-2 text-sm font-bold text-black transition hover:bg-jb-soft active:scale-[0.97]">
        <Compass size={16} aria-hidden /> Take the tour
      </button>
    </div>
  );
}

function HelpHome() {
  const { user } = useAuth();
  const { data, error, loading } = useApi("/help/guides");
  const [q, setQ] = useState("");
  const mine = new Set(user?.role_ids || []);
  return (
    <>
      <PageHeader title="Help Desk" plain="Help center" sub="Step-by-step guides for every part of JB Elite One. Search them, or ask how to do something." actions={<TourLink />} />
      <div className="space-y-5">
        <AskBox />
        <div className="relative">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/45" aria-hidden />
          <label htmlFor="help-search" className="sr-only">Search the guides</label>
          <input id="help-search" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search the guides"
            className="w-full rounded-xl border border-white/10 bg-ink-800/90 py-2.5 pl-9 pr-3 text-sm text-white placeholder:text-white/45 focus:border-jb focus:outline-none" />
        </div>
        <SearchResults q={q} />
        {error && <Alert>{error}</Alert>}
        {loading && !data && <p className="text-sm text-white/50">Loading guides…</p>}
        <section aria-label="Guides">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-white/55">Guides</h2>
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {data?.items.map((g) => (
              <li key={g.slug}>
                <Link to={`/help/${g.slug}`} className="card block h-full p-4 transition hover:border-jb/40">
                  <span className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white">{g.title}</span>
                    {(g.primary || []).some((r) => mine.has(r)) && <Badge tone="blue">For you</Badge>}
                  </span>
                  <span className="mt-1 block text-sm text-white/60">{g.summary}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}

function GuidePage() {
  const { slug } = useParams();
  const { hash } = useLocation();
  const { data, error, loading } = useApi(`/help/guides/${slug}`);
  useLayoutEffect(() => {
    if (!data) return;
    const el = hash && document.getElementById(decodeURIComponent(hash.slice(1)));
    if (el) el.scrollIntoView(); else window.scrollTo(0, 0);
  }, [data, hash]);
  const toc = data?.sections.filter((s) => s.level === 2 && s.heading !== "Overview") || [];
  return (
    <>
      <Link to="/help" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} aria-hidden />All guides</Link>
      {error && <Alert>{error}</Alert>}
      {loading && !data && <SkeletonRows rows={3} />}
      {data && (
        <div className="flex gap-8">
          <article className="min-w-0 max-w-3xl flex-1">
            <PageHeader title={data.title} sub={data.summary} />
            <div className="card p-5 sm:p-6"><Markdown>{data.markdown}</Markdown></div>
          </article>
          {toc.length > 0 && (
            <nav aria-label="On this page" className="sticky top-6 hidden h-fit w-56 shrink-0 xl:block">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-white/55">On this page</h2>
              <ul className="mt-2 space-y-1.5 text-sm">
                {toc.map((s) => <li key={s.anchor}><Link to={`#${s.anchor}`} className="text-white/60 hover:text-white">{s.heading}</Link></li>)}
              </ul>
            </nav>
          )}
        </div>
      )}
    </>
  );
}

export default function Help() {
  return (
    <Routes>
      <Route index element={<HelpHome />} />
      <Route path=":slug" element={<GuidePage />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
