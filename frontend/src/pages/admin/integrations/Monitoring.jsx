import { useEffect, useId, useState } from "react";
import { useApi } from "@/lib/useApi";
import { fmtDateTime, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Alert } from "@/components/ui";
import InfoTip from "@/components/ui/InfoTip";
import { SkeletonRows } from "@/components/ui/Skeleton";

const pct = (v) => (v == null ? "n/a" : `${v}%`);

/** Latency over the last checks, drawn as a soft area so a spike is easy to see. */
function Spark({ points }) {
  const gid = useId().replace(/:/g, "");
  if (!points || points.length < 2) {
    return <div className="grid h-14 place-items-center rounded-xl bg-ink-800 text-xs text-white/35">Not enough checks to draw a line yet</div>;
  }
  const w = 320, h = 56, pad = 4;
  const max = Math.max(...points, 1);
  const xy = points.map((p, i) => [(i / (points.length - 1)) * w, h - pad - (p / max) * (h - pad * 2)]);
  const line = xy.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label={`Latency of the last ${points.length} checks, highest ${max} ms`}
         className="h-14 w-full text-jb-soft">
      <defs>
        <linearGradient id={gid} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="currentColor" stopOpacity="0.28" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${line} L${w},${h} L0,${h} Z`} fill={`url(#${gid})`} />
      <path d={line} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

function Stat({ label, value, tip }) {
  return (
    <div className="rounded-xl bg-ink-800 px-3.5 py-3">
      <dt className="flex items-center gap-1 text-xs text-white/45">{label}{tip && <InfoTip size={12} text={tip} />}</dt>
      <dd className="mt-1 text-lg font-semibold tabular-nums text-white">{value}</dd>
    </div>
  );
}

/** Uptime, latency and the latest checks for one integration, from the monitoring job's history. */
export default function Monitoring({ it, monitoring, refreshKey }) {
  const { data, error, loading, reload } = useApi(`/admin/integrations/${it.key}/history`, { limit: 20 });
  const [all, setAll] = useState(false);
  useEffect(() => { if (refreshKey) reload(); }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const rows = data?.items || [];
  const shown = all ? rows : rows.slice(0, 5);
  const mock = it.mode === "mock";

  return (
    <section aria-label={`${it.name} monitoring`} className="rounded-2xl bg-ink-900/70 p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-[0.14em] text-white/45">Monitoring</h3>
        <p className="text-xs text-white/40">
          {monitoring?.enabled ? `Checked about every ${monitoring.interval_minutes} minutes` : "Automatic checks are off"}
          {mock && <InfoTip size={12} className="ml-1 align-middle" text="This runs the built-in stand-in, so a green check proves our code works, not that an outside service does." />}
        </p>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Uptime 24h" value={pct(it.uptime_24h)} tip="Share of checks in the last 24 hours that passed." />
        <Stat label="Uptime 7d" value={pct(it.uptime_7d)} tip="Share of checks in the last 7 days that passed." />
        <Stat label="Avg latency" value={it.avg_latency_ms == null ? "n/a" : `${it.avg_latency_ms} ms`} tip="Average time a passing check took over the last 7 days." />
        <Stat label="Last check" value={it.last_check ? timeAgo(it.last_check.at) || "just now" : "never"} />
      </dl>
      <div className="mt-3"><Spark points={it.sparkline} /></div>
      {it.inbound && (
        <p className="mt-3 text-xs text-white/50">
          {it.inbound.label}: {it.inbound.last_received ? `last received ${fmtDateTime(it.inbound.last_received)}` : "nothing received yet"}, {it.inbound.count_24h} in the last 24 hours.
        </p>
      )}
      <ul className="mt-3 divide-y divide-white/[0.05]" aria-label="Latest checks">
        {loading && !data && !error && <li className="py-3"><SkeletonRows rows={2} label="Loading checks" /></li>}
        {error && <li className="py-3"><Alert>{error}</Alert></li>}
        {data && rows.length === 0 && <li className="py-3 text-sm text-white/45">No checks yet. Press Test to run the first one.</li>}
        {shown.map((r) => (
          <li key={r.at + r.by} className="flex items-start gap-3 py-2.5">
            <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", r.skipped ? "bg-white/25" : r.ok ? "bg-emerald-400" : "bg-red-400")} aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="text-sm text-white/80">{r.detail || (r.ok ? "Passed" : "Failed")}</p>
              <p className="mt-0.5 text-xs text-white/40">
                {r.skipped ? "Skipped" : r.ok ? "Passed" : "Failed"} · {fmtDateTime(r.at)} · {r.latency_ms} ms · {r.mode} · {r.by === "manual" ? "by hand" : r.by}
              </p>
            </div>
          </li>
        ))}
      </ul>
      {rows.length > 5 && (
        <button type="button" onClick={() => setAll((v) => !v)} className="mt-1 text-xs font-medium text-jb-soft hover:underline">
          {all ? "Show fewer" : `Show all ${rows.length}`}
        </button>
      )}
    </section>
  );
}
