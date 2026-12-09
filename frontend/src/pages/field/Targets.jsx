import { useState } from "react";
import { fmtWhole } from "@/lib/format";
import { fmtDay } from "../service/common";
import { useApi } from "@/lib/useApi";
import { useMyCompanies } from "@/lib/companies";
import { Alert, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

const php = (m) => fmtWhole(m, "PHP");

function periods() {
  const d = new Date();
  const y = d.getFullYear();
  const m = d.getMonth() + 1;
  const q = Math.floor((m - 1) / 3) + 1;
  const prev = m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, "0")}`;
  return [
    { value: `${y}-${String(m).padStart(2, "0")}`, label: "This month" },
    { value: prev, label: "Last month" },
    { value: `${y}-Q${q}`, label: "This quarter" },
    { value: `${y}`, label: "This year" },
  ];
}

function Bar({ actual, forecast, target }) {
  const max = Math.max(target, forecast, 1);
  return (
    <div className="relative h-2.5 w-40 rounded-full bg-white/10" aria-hidden>
      <div className="absolute h-2.5 rounded-full bg-jb/35" style={{ width: `${Math.min(100, (100 * forecast) / max)}%` }} />
      <div className="absolute h-2.5 rounded-full bg-jb" style={{ width: `${Math.min(100, (100 * actual) / max)}%` }} />
      <div className="absolute -top-1 h-4.5 w-0.5 bg-white/70" style={{ left: `${Math.min(100, (100 * target) / max)}%`, height: 18 }} />
    </div>
  );
}

export default function Targets() {
  const opts = periods();
  const [period, setPeriod] = useState(opts[0].value);
  const { data, error, loading } = useApi("/field/targets", { period });
  const rows = data?.rows?.map((r) => ({ ...r, id: r.rep.id }));
  // SALES-23: targets, actuals and commission are kept in PHP, the group currency. Say so, and name the person's own
  // currency when it is not PHP, so an SGD rep does not read these as SGD.
  const own = [...new Set(useMyCompanies().map((c) => c.currency).filter((c) => c && c !== "PHP"))];
  return (
    <>
      <PageHeader title="Targets and commission forecast" sub="Sales targets against actual POs per rep, with forecast commission."
        actions={<Select aria-label="Period" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} options={opts} />} />
      <Alert>{error}</Alert>
      <p className="mb-3 text-[13px] text-white/60">
        {`All amounts are PHP group equivalents${own.length ? `: sales in ${own.join(" and ")} are converted to PHP at today's rate` : ""}.`}
      </p>
      <DataTable rows={rows} loading={loading} empty="No reps in your scope."
        columns={[
          { key: "rep", label: "Rep", render: (r) => r.rep.name },
          { key: "target", label: "Target", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.target_php_minor)}</span> },
          { key: "actual", label: "Actual", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.actual_php_minor)}<span className="block text-[11px] text-white/40">{php(r.windfall_php_minor)} windfall</span></span> },
          { key: "progress", label: "Progress", render: (r) => (
            <div className="space-y-1">
              <Bar actual={r.actual_php_minor} forecast={r.forecast_php_minor} target={r.target_php_minor} />
              <p className="text-[11px] text-white/50">{r.attainment_pct ?? "-"}% now · {r.forecast_attainment_pct ?? "-"}% forecast</p>
            </div>
          ) },
          { key: "pipeline", label: "Weighted pipeline", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.pipeline_weighted_php_minor)}</span> },
          { key: "earned", label: "Commission earned", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.commission_earned_php_minor)}</span> },
          { key: "fc", label: "Commission forecast", className: "text-right", render: (r) => <span className="tabular-nums font-semibold text-jb-soft">{php(r.commission_forecast_php_minor)}</span> },
        ]} />
      {data && (
        <p className="mt-3 text-xs text-white/40">
          {fmtDay(data.start)} to {fmtDay(data.last_day)}{data.past ? " (closed period: actuals only)" : ""} · team total {php(data.totals.actual_php_minor)} of {php(data.totals.target_php_minor)} target ·
          commission {data.plan.rate_pct}% (windfall x{data.plan.windfall_multiplier}); pipeline weighted by stage
          {" "}({Object.entries(data.plan.pipeline_weights).map(([k, v]) => `${k} ${v * 100}%`).join(", ")}).
          {data.plan.placeholder && " Rates and targets are placeholders until JB Elite's rulebook is confirmed."}
        </p>
      )}
    </>
  );
}
