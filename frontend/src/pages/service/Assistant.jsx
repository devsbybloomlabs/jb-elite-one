import { useState } from "react";
import { ArrowRight, BookOpen, Bot } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { Alert, Input, PageHeader } from "@/components/ui";
import { Card } from "@/components/biz";
import { openAce } from "@/components/layout/AceLauncher";

const EXAMPLES = ["Handler shows vacuum error on pick and place", "Contactor pins leave marks on the leads", "Test results drift after warm up"];

/** AI-03: technical support assistant for engineers, grounded in past fixes, machine history and the knowledge base. */
export default function Assistant() {
  const [q, setQ] = useState("");
  const [serial, setSerial] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const [res, setRes] = useState(null);
  const ask = async (question) => {
    if (!question.trim()) return;
    setBusy(true); setErr(null);
    try {
      setRes({ question, ...(await api.post("/service/ai/assist", { question, serial_no: serial.trim() || null })).data });
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  };
  return (
    <>
      <PageHeader title="Technical support assistant" sub="Ask about a machine fault. Answers draw on past repairs, the machine's history and the manuals." />
      <section className="card card-glow mb-5 p-4" aria-label="Ask the assistant">
        <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="space-y-3">
          <div className="flex items-center gap-2">
            <Bot size={18} className="shrink-0 text-jb" aria-hidden />
            <label htmlFor="assist-q" className="sr-only">Describe the problem</label>
            <input id="assist-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Describe the symptom, error code or part"
              className="min-w-0 flex-1 bg-transparent py-2 text-sm text-white placeholder:text-white/55 focus:outline-none" />
            <button type="submit" disabled={busy} aria-label="Ask" className="hit-44 grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb text-black transition hover:bg-jb-soft disabled:opacity-50">
              <ArrowRight size={16} />
            </button>
          </div>
          <Input aria-label="Machine serial (optional)" placeholder="Machine serial (optional)" className="w-full sm:w-64" value={serial} onChange={(e) => setSerial(e.target.value)} />
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {EXAMPLES.map((s) => (
            <button key={s} type="button" onClick={() => { setQ(s); ask(s); }} className="rounded-full bg-white/5 px-3 py-1 text-xs text-white/60 hover:bg-white/10 hover:text-white">{s}</button>
          ))}
        </div>
        <p className="mt-2 text-xs text-white/50">This answers machine faults from repair history and manuals. For anything else, <button type="button" onClick={() => openAce(q)} className="text-jb-soft hover:underline">ask JB AI</button>.</p>
      </section>
      <Alert>{err}</Alert>
      {busy && <p role="status" className="text-sm text-white/50">Thinking…</p>}
      {res && !busy && (
        <Card title="Answer">
          <p className="mb-1 text-xs text-white/55">{res.question}</p>
          <p role="status" className="whitespace-pre-wrap text-sm leading-relaxed text-white/90">{res.answer}</p>
          {res.steps?.length > 0 && (
            <ol className="mt-4 space-y-2 text-sm">
              {res.steps.map((s, i) => (
                <li key={i} className="flex gap-3 rounded-xl bg-ink-900 p-3">
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-jb/15 text-xs font-bold text-jb-soft">{i + 1}</span>
                  <div className="min-w-0"><p className="text-white/90">{s.step || s}</p>{s.why && <p className="mt-0.5 text-xs text-white/55">{s.why}</p>}</div>
                </li>
              ))}
            </ol>
          )}
          {res.sources?.length > 0 && (
            <div className="mt-4">
              <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-white/55">Sources</h3>
              <ul className="space-y-1 text-sm">
                {res.sources.map((s, i) => (
                  <li key={s.id || i} className="flex items-center gap-2 text-white/75"><BookOpen size={14} className="text-white/55" /> {s.title || s.number || s.label || String(s)}{s.type && <span className="text-xs text-white/55">{s.type}</span>}</li>
                ))}
              </ul>
            </div>
          )}
          <p className="mt-4 text-xs text-white/55">Suggestions only. Follow site safety rules and the manufacturer's manual.</p>
        </Card>
      )}
    </>
  );
}
