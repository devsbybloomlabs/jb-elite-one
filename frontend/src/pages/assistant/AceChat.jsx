import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUp, Check, Eye, ExternalLink, Pencil, Plus, Sparkles, X } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { Alert } from "@/components/ui";
import InfoTip from "@/components/ui/InfoTip";

export const ACE_TIP = "JB AI reads and prepares work in JB Elite One as you. It only sees what your role allows, and nothing changes until you press Confirm.";
const EXAMPLES = ["Show overdue invoices", "What is the forecast?", "List my open tasks", "Open service tickets", "Create a task to follow up on the pending quotes", "Clock me in"];

/** One tool the assistant used: what it read (a read), or what it wants to do (a change, with Confirm / Cancel). */
function StepCard({ step, onConfirm, onCancel, onNavigate }) {
  const proposed = step.proposed || step.action_id;
  const state = step.status; // proposed | executed | failed | cancelled | running (changes), or an HTTP status number (reads)
  const Icon = step.write ? Pencil : Eye;
  const failed = step.ok === false || state === "failed";
  return (
    <div className={`rounded-xl bg-ink-800 p-3 text-sm ${failed ? "ring-1 ring-red-400/30" : ""}`} data-testid="ace-step">
      <div className="flex items-start gap-2">
        <Icon size={15} className={`mt-0.5 shrink-0 ${step.write ? "text-amber-300" : "text-jb"}`} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="font-medium text-white/90">{step.write ? "Wants to do" : "Looked at"}: {step.label}</p>
          <p className="text-xs text-white/50">{step.module} {step.write ? "change" : "data"} · {step.method} {step.path}</p>
          {!proposed && step.summary && <p className="mt-1.5 whitespace-pre-wrap text-xs leading-relaxed text-white/70">{step.summary}</p>}
          {step.error && <p className="mt-1.5 text-xs text-red-300">{step.error}</p>}
          {proposed && state === "proposed" && (
            <div className="mt-2.5 flex gap-2">
              <button type="button" onClick={() => onConfirm(step)} className="inline-flex items-center gap-1.5 rounded-full bg-jb px-3.5 py-1.5 text-xs font-semibold text-black transition hover:bg-jb-soft">
                <Check size={13} aria-hidden /> Confirm
              </button>
              <button type="button" onClick={() => onCancel(step)} className="inline-flex items-center gap-1.5 rounded-full bg-white/5 px-3.5 py-1.5 text-xs text-white/70 transition hover:bg-white/10">
                <X size={13} aria-hidden /> Cancel
              </button>
            </div>
          )}
          {proposed && state === "running" && <p className="mt-2 text-xs text-white/50" role="status">Running…</p>}
          {proposed && state === "executed" && (
            <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-emerald-300" role="status">
              <Check size={13} aria-hidden /> Done{step.summary && step.summary !== "Waiting for your confirmation." ? `: ${step.summary}` : ""}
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

function Turn({ turn, ...handlers }) {
  if (turn.role === "user") {
    return <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-jb/15 px-4 py-2.5 text-sm text-white">{turn.text}</div>;
  }
  return (
    <div className="mr-auto w-full max-w-[92%] space-y-2">
      {turn.text && <div className="whitespace-pre-wrap rounded-2xl rounded-bl-md bg-ink-900 px-4 py-3 text-sm leading-relaxed text-white/90">{turn.text}</div>}
      {(turn.steps || []).map((s, i) => <StepCard key={s.action_id || `${s.tool}-${i}`} step={s} {...handlers} />)}
      {turn.notice && <p className="text-xs text-amber-300">{turn.notice}</p>}
      {turn.sources?.length > 0 && (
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

/** The chat itself. `compact` is the drawer opened from the top bar; the /assistant page uses the roomy layout. */
export default function AceChat({ compact = false, sessionId, onSession, onNavigate, autoFocus = true }) {
  const [turns, setTurns] = useState([]);
  const [sid, setSid] = useState(sessionId || null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [mock, setMock] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    setSid(sessionId || null);
    if (!sessionId) { setTurns([]); return; }
    api.get(`/ai/agent/sessions/${sessionId}`).then((r) => setTurns(r.data.turns || [])).catch((e) => setErr(errorText(e)));
  }, [sessionId]);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, [turns, busy]);

  const patchStep = (actionId, patch) => setTurns((ts) => ts.map((t) => ({
    ...t, steps: (t.steps || []).map((s) => (s.action_id === actionId ? { ...s, ...patch } : s)),
  })));

  const send = async (message) => {
    const m = message.trim();
    if (!m || busy) return;
    setErr(""); setText(""); setBusy(true);
    setTurns((ts) => [...ts, { role: "user", text: m }]);
    try {
      const { data } = await api.post("/ai/agent/chat", { message: m, session_id: sid });
      setSid(data.session_id); onSession?.(data.session_id); setMock(!!data.mock);
      setTurns((ts) => [...ts, { role: "assistant", text: data.answer, steps: data.steps, sources: data.sources, notice: data.notice }]);
    } catch (e) {
      setErr(errorText(e));
    } finally { setBusy(false); }
  };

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

  return (
    <div className={`flex min-h-0 flex-col ${compact ? "h-full" : "h-[calc(100dvh-18rem)] min-h-[420px]"}`}>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1" aria-live="polite" data-testid="ace-thread">
        {turns.length === 0 && !busy && (
          <div className="grid h-full place-items-center">
            <div className="max-w-md text-center">
              <span className="mx-auto mb-3 grid h-11 w-11 place-items-center rounded-full bg-jb/15 text-jb"><Sparkles size={20} aria-hidden /></span>
              <h2 className="text-lg font-semibold text-white">Ask JB AI</h2>
              <p className="mt-1 text-sm text-white/60">Look things up across JB Elite One, or ask JB AI to prepare a task or action for you to confirm.</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {EXAMPLES.map((s) => (
                  <button key={s} type="button" onClick={() => send(s)} className="rounded-full bg-white/5 px-3 py-1.5 text-xs text-white/65 transition hover:bg-white/10 hover:text-white">{s}</button>
                ))}
              </div>
            </div>
          </div>
        )}
        {turns.map((t, i) => <Turn key={i} turn={t} onConfirm={confirm} onCancel={cancel} onNavigate={onNavigate} />)}
        {busy && <p role="status" className="text-sm text-white/50">JB AI is working…</p>}
        <div ref={endRef} />
      </div>
      {err && <div className="mt-2"><Alert>{err}</Alert></div>}
      {mock && <p className="mt-2 text-[11px] text-white/40">Demo mode: JB AI is using built-in matching until an AI provider key is connected.</p>}
      <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="mt-3 flex items-center gap-2 rounded-full bg-ink-900 py-1.5 pl-4 pr-1.5">
        <label htmlFor={compact ? "ace-input-drawer" : "ace-input"} className="sr-only">Message JB AI</label>
        <input id={compact ? "ace-input-drawer" : "ace-input"} value={text} onChange={(e) => setText(e.target.value)} autoFocus={autoFocus} maxLength={2000}
               placeholder="Ask JB AI, for example: show overdue invoices"
               className="min-w-0 flex-1 bg-transparent py-1.5 text-sm text-white placeholder:text-white/45 focus:outline-none" />
        {turns.length > 0 && (
          <button type="button" onClick={fresh} aria-label="New chat" title="New chat" className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-white/55 transition hover:bg-white/10 hover:text-white">
            <Plus size={16} />
          </button>
        )}
        <button type="submit" disabled={busy || !text.trim()} aria-label="Send" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb text-black transition hover:bg-jb-soft disabled:opacity-40">
          <ArrowUp size={16} />
        </button>
      </form>
    </div>
  );
}

export function AceTitle() {
  return <span className="inline-flex items-center gap-1.5">JB AI <InfoTip text={ACE_TIP} /></span>;
}
