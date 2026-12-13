import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowUp, Check, Eye, ExternalLink, MessageSquare, Pencil, Plus, Search, Sparkles, X } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Alert } from "@/components/ui";
import InfoTip from "@/components/ui/InfoTip";
import TextGenerate from "@/components/ui/motion/TextGenerate";
import LatticeLoader from "@/components/ui/motion/LatticeLoader";
import ThoughtLine from "@/components/ui/motion/ThoughtLine";
import { CyclingPlaceholder, Vanish } from "@/components/ui/motion/VanishInput";
import { StateTick } from "@/components/ui";
import HoldButton from "@/components/ui/motion/HoldButton";

export const ACE_TIP = "JB AI reads and prepares work in JB Elite One as you. It only sees what your role allows, and nothing changes until you press Confirm.";
// suggestions follow the person's modules, so nobody is offered a question their role cannot answer
const EXAMPLE_SETS = [
  ["sales", "Which customers haven't I visited this month?"], ["sales", "Which deals are going quiet?"],
  ["service", "Which customers are due for maintenance?"], ["intel", "Revenue forecast for next month"],
  ["finance", "Show overdue invoices"], ["purchasing", "Which purchase orders are late?"],
  ["logistics", "Which shipments are late?"], ["hr", "Who is on leave this week?"], ["inventory", "What stock is running low?"],
  [null, "What is waiting for my approval?"], [null, "List my open tasks"], [null, "Create a task to call a customer tomorrow"],
];
export const examplesFor = (can) => [
  ...EXAMPLE_SETS.filter(([m]) => m && can(m)).slice(0, 4), ...EXAMPLE_SETS.filter(([m]) => !m),
].slice(0, 6).map(([, q]) => q);

/** One tool the assistant used: what it read (a read), or what it wants to do (a change, with Confirm / Cancel). */
function StepCard({ step, answer, onConfirm, onCancel, onNavigate }) {
  const proposed = step.proposed || step.action_id;
  const state = step.status; // proposed | executed | failed | cancelled | running (changes), or an HTTP status number (reads)
  const Icon = step.write ? Pencil : Eye;
  const failed = step.ok === false || state === "failed";
  return (
    <div className={`rounded-xl bg-ink-900 p-3 text-sm ${failed ? "ring-1 ring-red-400/30" : ""}`} data-testid="ace-step">
      <div className="flex items-start gap-2">
        <Icon size={15} className={`mt-0.5 shrink-0 ${step.write ? "text-amber-300" : "text-jb"}`} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="font-medium text-white/90">{step.write ? "Wants to do" : failed ? "Couldn't look at" : "Looked at"}: {step.label}</p>
          {step.write && step.where && <p className="text-xs text-white/50">In {step.where.label}</p>}
          {!proposed && !step.write && step.ok !== false && step.where && (
            <p className="mt-1 text-xs text-white/50">
              From <Link to={step.where.link} onClick={onNavigate} className="text-jb-soft hover:underline">{step.where.label}</Link>
            </p>
          )}
          {!proposed && step.write && step.summary && <p className="mt-1.5 whitespace-pre-wrap text-xs leading-relaxed text-white/70">{step.summary}</p>}
          {step.error && !(answer || "").includes(step.error) && <p className="mt-1.5 text-xs text-red-300">{step.error}</p>}
          {proposed && state === "proposed" && (
            <div className="mt-2.5 flex gap-2">
              {/* on a phone Confirm is held (HoldButton) so a stray tap never runs a change; a click elsewhere */}
              <HoldButton onConfirm={() => onConfirm(step)} fillClassName="bg-black/20" className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-jb px-4 py-1.5 text-xs font-semibold text-black transition hover:bg-jb-soft">
                <Check size={13} aria-hidden /> Confirm
              </HoldButton>
              <button type="button" onClick={() => onCancel(step)} className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-white/5 px-4 py-1.5 text-xs text-white/70 transition hover:bg-white/10 active:scale-95">
                <X size={13} aria-hidden /> Cancel
              </button>
            </div>
          )}
          {proposed && state === "running" && <p className="mt-2 text-xs text-white/50" role="status">Running…</p>}
          {proposed && state === "executed" && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-emerald-300" role="status">
              <StateTick size={14} /> Done{step.summary && step.summary !== "Waiting for your confirmation." ? `: ${step.summary}` : ""}
              {step.link && <Link to={step.link} onClick={onNavigate} className="inline-flex items-center gap-1 text-jb-soft hover:underline">Open <ExternalLink size={11} aria-hidden /></Link>}
            </p>
          )}
          {proposed && state === "failed" && <p className="mt-2 text-xs text-red-300" role="status">Did not go through: {step.summary || step.error}</p>}
          {proposed && state === "cancelled" && <p className="mt-2 text-xs text-white/50" role="status">Cancelled. Nothing changed.</p>}
        </div>
      </div>
    </div>
  );
}

/** A read that went through: folded into the Thought Line. Changes (Confirm cards) and failed reads stay in view. */
const quietRead = (s) => !s.say && !s.write && !s.proposed && !s.action_id && s.ok !== false && s.status !== "failed";

function Turn({ turn, onSettled, ...handlers }) {
  const [shown, setShown] = useState(!turn.fresh);
  const settled = useRef(onSettled);
  settled.current = onSettled;
  // scroll once the step cards (a Confirm card) are on screen, not when the last word is typed
  useEffect(() => { if (shown && turn.fresh) settled.current?.(); }, [shown, turn.fresh]);
  if (turn.role === "user") {
    return <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-jb/15 px-4 py-2.5 text-[15px] text-white">{turn.text}</div>;
  }
  const steps = (turn.steps || []).filter((s) => !s.say);
  const reads = steps.filter(quietRead);
  const rest = steps.filter((s) => !quietRead(s));
  return (
    <div className="mr-auto w-full max-w-[94%] space-y-2">
      {/* P21 H2: what JB AI looked at folds into one line ("Looked at 2 things, 1.4 s"); it opens to the read cards */}
      {reads.length > 0 && (
        <ThoughtLine working={false} steps={reads.map((s) => ({ label: s.label, status: "done" }))} elapsed={turn.took} data-testid="ace-thought" className="px-1">
          <div className="space-y-2">{reads.map((s, i) => <StepCard key={`${s.tool}-${i}`} step={s} answer={turn.text} {...handlers} />)}</div>
        </ThoughtLine>
      )}
      {turn.text && (
        <div className="whitespace-pre-wrap rounded-2xl rounded-bl-md bg-ink-900 px-4 py-3 text-[15px] leading-relaxed text-white/90">
          {/* a fresh answer comes in word by word (Text Generate Effect), then the step cards and sources follow */}
          {turn.fresh ? <TextGenerate text={turn.text} onDone={() => setShown(true)} /> : turn.text}
        </div>
      )}
      {(shown || !turn.text) && rest.map((s, i) => <StepCard key={s.action_id || `${s.tool}-${i}`} step={s} answer={turn.text} {...handlers} />)}
      {shown && turn.notice && <p className="text-xs text-amber-300">{turn.notice}</p>}
      {shown && turn.sources?.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-white/50">
          <span>Sources:</span>
          {turn.sources.map((s, i) => (
            <Link key={`${s.id}-${i}`} to={s.link} onClick={handlers.onNavigate} className="rounded-full bg-white/5 px-2.5 py-1 text-white/70 transition hover:bg-white/10 hover:text-white">{s.label}</Link>
          ))}
        </div>
      )}
    </div>
  );
}

// rows share the look of Search's results: a small tinted tile, then the line
const suggestionRow = "flex min-h-[56px] w-full items-center gap-3 rounded-2xl px-3 py-2 text-left transition-colors hover:bg-white/[0.06] active:bg-white/[0.06] sm:min-h-[46px] sm:py-1.5";
function SuggestionRow({ icon: Icon, onClick, children }) {
  return (
    <button type="button" onClick={onClick} className={suggestionRow}>
      <span aria-hidden className="grid h-9 w-9 shrink-0 place-items-center rounded-[10px] bg-white/[0.07] text-jb-soft sm:h-8 sm:w-8"><Icon size={18} strokeWidth={2} /></span>
      <span className="line-clamp-2 min-w-0 flex-1 text-[16px] font-semibold leading-snug text-white/90 sm:text-[15px]">{children}</span>
    </button>
  );
}

/** The chat itself. `layout` is "page" (the /assistant page, roomy), "drawer" (compact) or "modal" (the popup: a big input
 *  on top, suggestions and recent chats when empty, answers and confirm cards below). */
export default function AceChat({ layout = "page", sessionId, onSession, onNavigate, autoFocus = true, initialQuestion, sessions = [], onPickSession, onSearch }) {
  const modal = layout === "modal";
  const compact = layout === "drawer";
  const [turns, setTurns] = useState([]);
  const [sid, setSid] = useState(sessionId || null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [mock, setMock] = useState(false);
  const endRef = useRef(null);
  const sent = useRef(""); // the hand-over question already asked
  const asking = useRef(false); // a question is on its way: an empty-session reset must not wipe it
  const { can } = useAuth();
  const examples = examplesFor(can);
  const own = useRef(null); // a session this chat started itself: its turns are already on screen
  const inputRef = useRef(null);
  const vanish = useRef(null);  // the sent words drift away as the input clears (Placeholders and Vanish Input)
  const placeholders = ["Ask JB AI anything", ...examples];

  useEffect(() => {
    setSid(sessionId || null);
    if (!sessionId) { own.current = null; if (!asking.current) setTurns([]); return; }
    if (sessionId === own.current) return;
    api.get(`/ai/agent/sessions/${sessionId}`).then((r) => setTurns(r.data.turns || [])).catch((e) => setErr(errorText(e)));
  }, [sessionId]);
  const toEnd = useCallback(() => endRef.current?.scrollIntoView({ block: "end" }), []);
  useEffect(() => { toEnd(); }, [turns, busy, toEnd]);

  const patchStep = (actionId, patch) => setTurns((ts) => ts.map((t) => ({
    ...t, steps: (t.steps || []).map((s) => (s.action_id === actionId ? { ...s, ...patch } : s)),
  })));

  const send = useCallback(async (message) => {
    const m = message.trim();
    if (!m || busy) return;
    if (inputRef.current?.value.trim() === m) vanish.current?.go(inputRef.current);
    setErr(""); setText(""); setBusy(true); asking.current = true;
    setTurns((ts) => [...ts, { role: "user", text: m }]);
    const t0 = performance.now();
    try {
      const { data } = await api.post("/ai/agent/chat", { message: m, session_id: sid });
      own.current = data.session_id;
      setSid(data.session_id); onSession?.(data.session_id); setMock(!!data.mock);
      const took = (performance.now() - t0) / 1000;
      setTurns((ts) => [...ts, { role: "assistant", fresh: true, took, text: data.answer, steps: data.steps, sources: data.sources, notice: data.notice }]);
    } catch (e) {
      setErr(errorText(e));
    } finally { setBusy(false); asking.current = false; }
  }, [busy, sid, onSession]);

  // a question handed over from Search is asked as soon as the popup opens
  useEffect(() => {
    if (initialQuestion && sent.current !== initialQuestion) { sent.current = initialQuestion; send(initialQuestion); }
  }, [initialQuestion, send]);

  const confirm = async (step) => {
    patchStep(step.action_id, { status: "running" });
    try {
      const { data } = await api.post(`/ai/agent/actions/${step.action_id}/confirm`);
      patchStep(step.action_id, { status: data.status, summary: data.ok ? data.summary : data.error, link: data.link });
    } catch (e) {
      patchStep(step.action_id, { status: "failed", summary: errorText(e) });
    }
  };
  const cancel = async (step) => {
    try {
      await api.post(`/ai/agent/actions/${step.action_id}/cancel`);
      patchStep(step.action_id, { status: "cancelled" });
    } catch (e) { setErr(errorText(e)); }
  };

  const fresh = () => { setSid(null); setTurns([]); setErr(""); onSession?.(null); };
  const handlers = { onConfirm: confirm, onCancel: cancel, onNavigate, onSettled: toEnd };
  const inputId = modal ? "ace-input-modal" : compact ? "ace-input-drawer" : "ace-input";

  const thread = (
    <>
      {turns.map((t, i) => <Turn key={i} turn={t} {...handlers} />)}
      {/* P21 H2: the working row is a Lattice Loader with a clock (cells still at Light and Off) */}
      {busy && <LatticeLoader label="JB AI is working" data-testid="ace-working" className="px-1 text-sm text-white/55" />}
      <div ref={endRef} />
    </>
  );
  const notes = (
    <>
      {err && <div className="mt-2"><Alert>{err}</Alert></div>}
      {mock && <p className="mt-2 text-[11px] text-white/40">Demo mode: JB AI is using built-in matching until an AI provider key is connected.</p>}
    </>
  );

  if (modal) {
    const empty = turns.length === 0 && !busy;
    return (
      <div className="flex min-h-0 flex-1 flex-col">
        <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="flex shrink-0 items-center gap-3 px-4 pb-1 pt-0 sm:px-5">
          <Sparkles size={22} className="shrink-0 text-jb" aria-hidden />
          <label htmlFor={inputId} className="sr-only">Message JB AI</label>
          <div className="relative min-w-0 flex-1">
            <input ref={inputRef} id={inputId} value={text} onChange={(e) => setText(e.target.value)} autoFocus={autoFocus} maxLength={2000} autoComplete="off" enterKeyHint="send" data-testid="ace-input"
                   placeholder="Ask JB AI anything" className="h-12 w-full bg-transparent text-[18px] font-medium text-white placeholder:text-transparent focus:outline-none sm:text-[20px]" />
            <CyclingPlaceholder items={placeholders} show={!text} className="text-[18px] font-medium text-white/40 sm:text-[20px]" />
            <Vanish ref={vanish} />
          </div>
          {turns.length > 0 && (
            <button type="button" onClick={fresh} aria-label="New chat" title="New chat" className="hit-44 grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/[0.08] text-white/70 transition active:scale-90"><Plus size={17} /></button>
          )}
          <button type="submit" disabled={busy || !text.trim()} aria-label="Send" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-jb text-black transition active:scale-90 disabled:opacity-35"><ArrowUp size={18} /></button>
        </form>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain px-4 pb-4 pt-2 sm:px-5" aria-live="polite" data-testid="ace-thread">
          {empty ? (
            <div className="-mx-2">
              <p className="px-3 pb-2 text-[13px] leading-snug text-white/45">JB AI sees what your role allows and asks before changing anything.</p>
              {onSearch && text.trim() && (
                <ul><li><SuggestionRow icon={Search} onClick={() => onSearch(text.trim())}>Search pages for “{text.trim()}”</SuggestionRow></li></ul>
              )}
              <p className="px-3 pb-1 pt-2 text-[13px] font-semibold text-white/45">Try asking</p>
              <ul>
                {examples.map((q) => <li key={q}><SuggestionRow icon={ArrowRight} onClick={() => send(q)}>{q}</SuggestionRow></li>)}
              </ul>
              {sessions.length > 0 && (
                <>
                  <p className="px-3 pb-1 pt-4 text-[13px] font-semibold text-white/45">Recent chats</p>
                  <ul>
                    {sessions.filter((s, i, all) => all.findIndex((o) => o.title === s.title) === i).slice(0, 4).map((s) => <li key={s.id}><SuggestionRow icon={MessageSquare} onClick={() => onPickSession?.(s.id)}>{s.title}</SuggestionRow></li>)}
                  </ul>
                </>
              )}
              {onSearch && !text.trim() && (
                <ul className="pt-3"><li><SuggestionRow icon={Search} onClick={() => onSearch("")}>Search pages</SuggestionRow></li></ul>
              )}
            </div>
          ) : thread}
          {notes}
        </div>
      </div>
    );
  }

  return (
    <div className={`flex min-h-0 flex-col ${compact ? "h-full" : "h-[calc(100dvh-13rem-var(--bottom-bar-h,0px))] min-h-[300px] lg:h-[calc(100dvh-18rem)] lg:min-h-[420px]"}`}>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1" aria-live="polite" data-testid="ace-thread">
        {turns.length === 0 && !busy && (
          <div className="grid h-full place-items-center">
            <div className="max-w-md text-center">
              <span className="mx-auto mb-3 grid h-11 w-11 place-items-center rounded-full bg-jb/15 text-jb"><Sparkles size={20} aria-hidden /></span>
              <h2 className="text-lg font-semibold text-white">Ask JB AI</h2>
              <p className="mt-1 text-sm text-white/60">Look things up across JB Elite One, or ask JB AI to prepare a task or action for you to confirm.</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {examples.map((s) => (
                  <button key={s} type="button" onClick={() => send(s)} className="rounded-full bg-white/5 px-3 py-1.5 text-xs text-white/65 transition hover:bg-white/10 hover:text-white">{s}</button>
                ))}
              </div>
            </div>
          </div>
        )}
        {thread}
      </div>
      {notes}
      <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="mt-3 flex items-center gap-2 rounded-full bg-ink-900 py-1.5 pl-4 pr-1.5">
        <label htmlFor={inputId} className="sr-only">Message JB AI</label>
        <div className="relative min-w-0 flex-1">
          <input ref={inputRef} id={inputId} value={text} onChange={(e) => setText(e.target.value)} autoFocus={autoFocus} maxLength={2000}
                 placeholder="Ask JB AI, for example: show overdue invoices"
                 className="w-full bg-transparent py-1.5 text-sm text-white placeholder:text-transparent focus:outline-none" />
          <CyclingPlaceholder items={placeholders} show={!text} className="text-sm text-white/45" />
          <Vanish ref={vanish} />
        </div>
        {turns.length > 0 && (
          <button type="button" onClick={fresh} aria-label="New chat" title="New chat" className="hit-44 grid h-8 w-8 shrink-0 place-items-center rounded-full text-white/55 transition hover:bg-white/10 hover:text-white">
            <Plus size={16} />
          </button>
        )}
        <button type="submit" disabled={busy || !text.trim()} aria-label="Send" className="hit-44 grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb text-black transition hover:bg-jb-soft disabled:opacity-40">
          <ArrowUp size={16} />
        </button>
      </form>
    </div>
  );
}

export function AceTitle() {
  return <span className="inline-flex items-center gap-1.5">JB AI <InfoTip text={ACE_TIP} /></span>;
}
