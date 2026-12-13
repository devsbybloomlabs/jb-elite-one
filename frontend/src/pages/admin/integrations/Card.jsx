import { ChevronDown, ExternalLink } from "lucide-react";
import { cn } from "@/lib/utils";
import SpotlightCard from "@/components/ui/motion/SpotlightCard";
import Fields from "./Fields";
import Monitoring from "./Monitoring";
import McpTools from "./McpTools";
import { Chip, NOTE_TONE, statusOf } from "./status";

function Steps({ it }) {
  return (
    <div>
      <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-white/45">How to set it up</h3>
      <ol className="mt-4 space-y-3.5">
        {it.steps.map((s, i) => (
          <li key={i} className="flex gap-3.5">
            <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-white text-xs font-bold text-ink-900" aria-hidden>{i + 1}</span>
            <p className="min-w-0 text-[15px] leading-relaxed text-white/85">{s}</p>
          </li>
        ))}
      </ol>
      {it.links.length > 0 && (
        <div className="mt-5 flex flex-wrap gap-2">
          {it.links.filter((l) => /^https?:\/\//i.test(l.url || "")).map((l) => (
            <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer"
               className="inline-flex items-center gap-1.5 rounded-full bg-ink-700 px-3.5 py-2 text-sm text-white/85 transition hover:bg-ink-600 hover:text-white">
              {l.label}<ExternalLink size={14} aria-hidden />
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

/** One integration: a summary row that opens into the setup steps, the fields and the monitoring. A Spotlight Card (P21
 *  H2: at Full a soft light follows the mouse); its health chip draws a Status Mark. */
export default function Card({ it, open, onToggle, onStatus, monitoring, testBusy, onTest, result, setResult, refreshKey, onChanged }) {
  const st = statusOf(it);
  const note = st.key === "fail" && it.last_check?.detail ? null : st.note;
  const panel = `integration-panel-${it.key}`;
  return (
    <SpotlightCard as="article" data-testid={`integration-${it.key}`} className="overflow-hidden rounded-2xl border border-white/[0.05] bg-ink-800">
      <button type="button" aria-expanded={open} aria-controls={panel} onClick={onToggle}
              className="flex w-full items-center gap-3.5 px-4 py-4 text-left transition hover:bg-white/[0.03] focus-visible:bg-white/[0.04] focus-visible:outline-none sm:gap-4 sm:px-5">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-ink-700 text-base font-semibold text-white" aria-hidden>
          {it.name.charAt(0).toUpperCase()}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <span className="text-base font-semibold text-white">{it.name}</span>
            <Chip status={st} />
            {note && <span className={cn("hidden text-sm sm:inline", NOTE_TONE[st.tone])}>{note}</span>}
          </span>
          <span className="mt-1 block text-sm leading-snug text-white/55 sm:line-clamp-1">{it.blurb}</span>
          {st.key === "fail" && it.last_check?.detail && (
            <span className="mt-1 block text-sm leading-snug text-red-300 line-clamp-2">{it.last_check.detail}</span>
          )}
        </span>
        {it.fields_total > 0 && (
          <span className="shrink-0 text-sm tabular-nums text-white/45" aria-label={`${it.fields_saved} of ${it.fields_total} settings saved`}>
            {it.fields_saved}/{it.fields_total}
          </span>
        )}
        <ChevronDown size={18} aria-hidden className={cn("shrink-0 text-white/45 transition-transform duration-200", open && "rotate-180")} />
      </button>
      {open && (
        <div id={panel} className="border-t border-white/[0.05] px-4 pb-5 pt-5 animate-in fade-in slide-in-from-top-1 duration-200 sm:px-5 sm:pb-6 sm:pt-6">
          <div className="grid gap-8 lg:grid-cols-[1.15fr_1fr] lg:gap-12">
            <Steps it={it} />
            <Fields it={it} onStatus={onStatus} testBusy={testBusy} onTest={onTest} result={result} setResult={setResult} />
          </div>
          {it.category === "MCP" && <div className="mt-7"><McpTools it={it} refreshKey={refreshKey} onRemoved={onChanged} /></div>}
          <div className="mt-7"><Monitoring it={it} monitoring={monitoring} refreshKey={refreshKey} /></div>
        </div>
      )}
    </SpotlightCard>
  );
}
