/** Loss report (P26F, Squadzip): why deals were lost in the range, by reason and by owner. A disclosure under the pipeline summary. */
import { useState } from "react";
import { useApi } from "@/lib/useApi";
import InfoTip from "@/components/ui/InfoTip";
import { loadGate } from "@/components/ui/LoadOrError";

export default function LossReport({ mine, start, refresh }) {
  const [open, setOpen] = useState(false);
  const { data, error, loading, reload } = useApi(open ? "/opportunities/loss-report" : null, { mine, start, refresh });
  const gate = open ? loadGate({ data, error, loading, reload }, { rows: 3 }) : null;
  return (
    <div className="mt-3">
      <div className="flex items-center gap-1">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} data-testid="loss-report-toggle"
              className="min-h-11 rounded-full text-[13px] font-semibold text-jb-soft hover:underline">{open ? "Hide loss report" : "Why deals were lost"}</button>
      <InfoTip label="Why deals were lost" />
      </div>
      {gate}
      {open && data && (
        <div className="mt-1 grid gap-4 md:grid-cols-2" data-testid="loss-report">
          <ul className="grid gap-1.5" aria-label="Lost by reason">
            {data.reasons.map((r) => (
              <li key={r.reason} className="text-[14px] text-white/85">
                <span className="flex justify-between"><span>{r.reason}</span><span className="tabular-nums text-white/60">{r.count} · {r.pct}%</span></span>
                <span className="mt-1 block h-1.5 rounded-full bg-white/[0.06]"><span className="block h-1.5 rounded-full bg-jb" style={{ width: `${r.pct}%` }} /></span>
              </li>
            ))}
            {!data.reasons.length && <li className="text-[14px] text-white/60">No lost deals in this range.</li>}
          </ul>
          <ul className="grid content-start gap-1 text-[14px]" aria-label="Lost by owner">
            {data.owners.slice(0, 8).map((o) => (
              <li key={o.id || o.name} className="flex justify-between text-white/85"><span className="truncate">{o.name}</span><span className="tabular-nums text-white/60">{o.count}</span></li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
