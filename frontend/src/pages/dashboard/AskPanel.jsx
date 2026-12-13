import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Sparkles } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const SUGGESTIONS = ["Why are sales below target?", "Which orders are late?", "How are collections and cash?", "What should I focus on?", "Which quotations are still open?"];
const MODULE = { sales_order: "logistics", quotation: "sales", opportunity: "sales", customer: "sales", rep: "kpi", purchase_order: "purchasing",
  invoice: "finance", supplier_invoice: "finance", ticket: "service", service_report: "service", visit: "field", machine: "service", inventory_item: "inventory" };

function Cite({ s }) {
  const { can } = useAuth();
  // the link's own module decides (an opportunity opens /intel/deals for intel users, else the customer page)
  const ok = can(s.link?.split("/")[1] || MODULE[s.type] || "dashboard");
  const cls = "inline-flex max-w-full items-center gap-1 truncate rounded-full bg-jb/15 px-2.5 py-0.5 text-xs text-jb-soft";
  return ok ? <Link to={s.link} className={`${cls} hover:bg-jb/25`}>{s.label}</Link> : <span className={cls}>{s.label}</span>;
}

/** CEO-07 / AI-06: plain-language questions answered from company data, with recommendations and citations. */
export default function AskPanel() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const ask = async (question) => {
    if (!question.trim()) return;
    setBusy(true);
    try { setRes((await api.post("/dashboard/ask", { question })).data); } catch (e) { setRes({ answer: errorText(e), confident: false }); } finally { setBusy(false); }
  };
  return (
    <section className="card card-glow p-4" aria-label="Ask about the business">
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex items-center gap-2">
        <Sparkles size={18} className="shrink-0 text-jb" aria-hidden />
        <label htmlFor="ask" className="sr-only">Ask a question</label>
        <input id="ask" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about sales, orders, cash"
          className="min-w-0 flex-1 bg-transparent py-2 text-sm text-white placeholder:text-white/35 focus:outline-none" />
        <button type="submit" disabled={busy} aria-label="Ask" className="hit-44 grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb text-black transition hover:bg-jb-soft disabled:opacity-50">
          <ArrowRight size={16} />
        </button>
      </form>
      <div className="-mx-4 mt-2 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 [&::-webkit-scrollbar]:hidden">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" onClick={() => { setQ(s); ask(s); }} className="hit-44 min-h-9 shrink-0 whitespace-nowrap rounded-full bg-white/5 px-3.5 py-1 text-xs text-white/60 hover:bg-white/10 hover:text-white sm:min-h-0 sm:shrink">{s}</button>
        ))}
      </div>
      {busy && <p role="status" className="mt-3 text-sm text-white/55">Looking through the records...</p>}
      {res && !busy && (
        <div className="mt-3 space-y-3 rounded-xl bg-inset p-3">
          <p role="status" className="text-sm leading-relaxed text-white/85">{res.answer}</p>
          {res.recommendations?.length > 0 && (
            <div aria-label="Recommended actions" role="group">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-white/50">Recommended actions</h3>
              <ol className="mt-1 list-decimal space-y-1 pl-5 text-sm text-white/80">
                {res.recommendations.map((r) => (
                  <li key={r.text}>{r.text}{r.source && <> <Cite s={r.source} /></>}</li>
                ))}
              </ol>
            </div>
          )}
          {res.sources?.length > 0 && (
            <div role="group" aria-label="Sources">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-white/50">Sources</h3>
              <ul className="mt-1 flex flex-wrap gap-1.5">{res.sources.map((s) => <li key={`${s.type}:${s.id}`} className="max-w-full"><Cite s={s} /></li>)}</ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
