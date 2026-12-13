/**
 * Lead studio (P21 I): a lead says what they need to see, or taps suggestion chips, and gets a dashboard made of the
 * sections they may view. Only the layout is generated; every number comes from the section registry and renders in
 * the same components as the first screens. Views can be saved, renamed, pinned, deleted and set as the first screen.
 *
 * P21 H2: the planner shows its work as a Thought Line (a breathing line with a clock while it reads the request, then
 * one folded line such as "Picked 3 sections, 0.4 s" that opens to the list). The summary under the preview follows the
 * view's period; its Rubber Segment changes the period that is saved with the view.
 */
import { useConfirm } from "@/components/biz";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Pin, PinOff, Sparkles, Star, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader } from "@/components/ui";
import { FigureRow, NeedsYou, SummaryCard, TodayList } from "@/components/today";
import PageLoad from "@/components/ui/motion/PageLoad";
import ThoughtLine from "@/components/ui/motion/ThoughtLine";

const sectionsWord = (n) => `${n} ${n === 1 ? "section" : "sections"}`;

function Rendered({ sections }) {
  if (!sections) return <div className="relative h-40"><div className="h-full animate-pulse rounded-card bg-ink-800" aria-busy="true" /><PageLoad overlay /></div>;
  if (!sections.length) return <p className="card p-5 text-[15px] text-white/60">None of these sections are open to you any more.</p>;
  const figures = sections.filter((s) => s.kind === "figure");
  const rest = sections.filter((s) => s.kind !== "figure");
  return (
    <div className="space-y-4" data-testid="studio-preview">
      <FigureRow figures={figures} label="Numbers" />
      <div className="grid gap-4 lg:grid-cols-2">
        {rest.map((s) => (s.kind === "needs"
          ? <NeedsYou key={s.key} title={s.label} items={s.items} empty="Nothing here right now." />
          : <TodayList key={s.key} s={s} />))}
      </div>
    </div>
  );
}

export default function Studio() {
  const [sp, setSp] = useSearchParams();
  const { data: sugg, error: suggErr } = useApi("/today/studio/suggestions");
  const { data: views, reload } = useApi("/today/studio/views");
  const { reload: reloadAuth } = useAuth();
  const [prompt, setPrompt] = useState("");
  const [picked, setPicked] = useState([]);  // section keys, in order
  const [title, setTitle] = useState("");
  const [period, setPeriod] = useState("day");
  const [rendered, setRendered] = useState(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [thought, setThought] = useState(null);  // the planner's last run: { steps, took, planner }
  const t0 = useRef(0);
  const openId = sp.get("view");

  const render = async (keys) => {
    setRendered(null);
    if (!keys.length) { setRendered([]); return; }
    try { setRendered((await api.post("/today/studio/render", { sections: keys })).data.sections); }
    catch (e) { toast.error(errorText(e)); setRendered([]); }
  };

  // ?view= opens a saved view
  useEffect(() => {
    const v = views?.items?.find((x) => x.id === openId);
    if (!v) return;
    setPicked(v.sections); setTitle(v.name); setPeriod(v.period); setPrompt(v.prompt || ""); render(v.sections);
  }, [openId, views]); // eslint-disable-line react-hooks/exhaustive-deps

  const plan = async (e) => {
    e?.preventDefault();
    if (prompt.trim().length < 2) return;
    setBusy(true); setNote(""); setThought(null);
    t0.current = performance.now();
    try {
      const r = (await api.post("/today/studio/plan", { prompt })).data;
      const keys = r.sections.map((s) => s.key);
      setThought({ took: (performance.now() - t0.current) / 1000, planner: r.planner, steps: r.sections.map((x) => ({ label: x.label || x.key, status: "done" })) });
      setPicked(keys); setTitle(r.title); setPeriod(r.period);
      setNote(r.matched ? "" : "Nothing matched those words, so here are your own numbers. Tap the chips to add more.");
      setSp({}, { replace: true });
      await render(keys);
    } catch (err) { toast.error(errorText(err)); } finally { setBusy(false); }
  };

  const toggle = (key) => {
    const next = picked.includes(key) ? picked.filter((k) => k !== key) : [...picked, key].slice(0, 10);
    setPicked(next); render(next);
  };

  const save = async () => {
    try {
      const body = { name: (title || "My view").slice(0, 80), sections: picked, period, prompt: prompt || null };
      const v = openId ? (await api.patch(`/today/studio/views/${openId}`, { name: body.name, sections: picked, period })).data
        : (await api.post("/today/studio/views", body)).data;
      toast.success(openId ? "View updated" : "View saved");
      reload(); setSp({ view: v.id }, { replace: true });
    } catch (e) { toast.error(errorText(e)); }
  };
  const patch = async (v, body, msg) => {
    try {
      await api.patch(`/today/studio/views/${v.id}`, body); toast.success(msg); reload();
      if ("first" in body) reloadAuth();  // where sign-in lands follows the first-screen choice
    } catch (e) { toast.error(errorText(e)); }
  };
  const [confirmUi, ask] = useConfirm();
  const remove = (v) => ask({ title: `Delete ${v.name}?`, text: v.first ? "Your role's screen comes back as your first screen." : undefined, action: "Delete", hold: true }, async () => {
    try { await api.delete(`/today/studio/views/${v.id}`); toast.success("View deleted"); if (openId === v.id) setSp({}, { replace: true }); reload(); }
    catch (e) { toast.error(errorText(e)); }
  });

  if (suggErr) return <><PageHeader title="Lead studio" /><Alert>{suggErr}</Alert></>;
  return (
    <div className="mx-auto max-w-6xl space-y-5" data-testid="studio-page">
      {confirmUi}
      <PageHeader title="Lead studio" sub="Say what you need to see today. The layout is made for you; the numbers come from the same records as everywhere else." />
      <form onSubmit={plan} className="card space-y-3 p-5">
        <label htmlFor="studio-prompt" className="text-[15px] font-semibold text-white">What do you need to see today?</label>
        <div className="flex flex-wrap gap-2">
          <Input id="studio-prompt" className="min-w-[240px] flex-1" value={prompt} maxLength={400} onChange={(e) => setPrompt(e.target.value)}
                 placeholder="For example: deals going quiet, quotations to send and my sign-offs" />
          <Button type="submit" state={busy ? "loading" : undefined} disabled={busy || prompt.trim().length < 2}><Sparkles size={15} /> Make my view</Button>
        </div>
        {(busy || thought) && (
          <ThoughtLine working={busy} label="Reading what you asked for" steps={thought?.steps || []} elapsed={thought?.took}
                       data-testid="studio-thought"
                       doneLabel={(n, t) => `Picked ${sectionsWord(n)}${thought?.planner === "ai" ? " with JB AI" : ""}${t != null ? `, ${t.toFixed(1)} s` : ""}`} />
        )}
        <div>
          <p className="mb-2 text-[13px] text-white/50">Or pick what to show</p>
          <ul className="flex flex-wrap gap-2" aria-label="Sections you can show">
            {(sugg?.items || []).map((s) => (
              <li key={s.key}>
                <button type="button" aria-pressed={picked.includes(s.key)} onClick={() => toggle(s.key)} title={s.help}
                        className={`min-h-11 rounded-full px-3.5 text-[14px] font-semibold transition ${picked.includes(s.key) ? "bg-jb text-black" : "bg-ink-800 text-white/80 hover:bg-ink-700"}`}>
                  {s.label}
                </button>
              </li>
            ))}
          </ul>
        </div>
      </form>

      {note && <p className="text-[14px] text-amber-300" role="status">{note}</p>}
      {(picked.length > 0 || rendered) && (
        <section aria-label="Your view" className="space-y-3">
          <div className="flex flex-wrap items-end gap-2">
            <Input className="min-w-[220px] flex-1" label="View name" value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} />
            <Button onClick={save} disabled={!picked.length}>{openId ? "Save changes" : "Save view"}</Button>
          </div>
          <Rendered sections={rendered} />
          {rendered?.length > 0 && <SummaryCard period={period} onPeriod={setPeriod} />}
        </section>
      )}

      <section aria-label="Saved views" className="card p-5">
        <h2 className="card-title">Saved views</h2>
        {!views?.items?.length ? <p className="mt-2 text-[15px] text-white/60">No saved views yet.</p> : (
          <ul className="mt-2 divide-y divide-white/[0.06]">
            {views.items.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center gap-2 py-2">
                <Link to={`/today/studio?view=${v.id}`} className="min-h-11 min-w-0 flex-1 py-2 text-[15px] font-semibold text-white hover:underline">
                  {v.pinned && <Pin size={13} className="mr-1.5 inline text-jb-soft" aria-label="Pinned" />}{v.name}
                  {v.first && <span className="ml-2 rounded-full bg-jb/15 px-2 py-0.5 text-[12px] text-jb-soft">First screen</span>}
                </Link>
                <Button variant="ghost" onClick={() => patch(v, { pinned: !v.pinned }, v.pinned ? "Unpinned" : "Pinned")} aria-label={`${v.pinned ? "Unpin" : "Pin"} ${v.name}`}>
                  {v.pinned ? <PinOff size={15} /> : <Pin size={15} />}
                </Button>
                <Button variant="ghost" onClick={() => patch(v, { first: !v.first }, v.first ? "Your role's screen is back" : "This is now your first screen")}
                        aria-label={v.first ? `Stop using ${v.name} as my first screen` : `Use ${v.name} as my first screen`}>
                  <Star size={15} className={v.first ? "fill-current text-jb-soft" : ""} />
                </Button>
                <Button variant="ghost" onClick={() => remove(v)} aria-label={`Delete ${v.name}`}><Trash2 size={15} /></Button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
