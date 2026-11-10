import { MoreVertical } from "lucide-react";
import { formatKpi } from "@/lib/format";

function Spark({ data }) {
  const w = 100, h = 36;
  const min = Math.min(...data), max = Math.max(...data);
  const pts = data.map((v, i) => [(i / (data.length - 1)) * w, h - 3 - ((v - min) / (max - min || 1)) * (h - 8)]);
  const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-9 w-full" preserveAspectRatio="none" aria-hidden>
      <path d={d} fill="none" stroke="#1F99DD" strokeWidth="1.8" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function KpiCard({ kpis }) {
  return (
    <section className="card rise p-5" aria-label="Key performance indicators">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="card-title">KPI</h2>
          <p className="card-sub">Key performance indicators</p>
        </div>
        <MoreVertical size={16} className="text-white/40" aria-hidden />
      </div>
      <div className="mt-5 grid grid-cols-3 gap-2">
        {kpis.map((k) => (
          <div key={k.key} className="rounded-2xl bg-black/40 p-3">
            <Spark data={k.spark} />
            <p className="mt-3 text-lg font-bold leading-none">{formatKpi(k)}</p>
            <p className="mt-1.5 text-[11px] leading-tight text-white/45">{k.label}</p>
            <p className={`mt-1 text-[11px] font-semibold ${k.delta >= 0 ? "text-jb-soft" : "text-rose-400"}`}>
              {k.delta >= 0 ? "+" : ""}{k.delta}%
            </p>
          </div>
        ))}
      </div>
    </section>
  );
}
