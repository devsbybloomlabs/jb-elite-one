// KPI-01 personal KPI card set, rendered by the self-service page (/me) for any signed-in user. Only ever shows
// the signed-in person's own figures (GET /api/kpi/me).
import { useState } from "react";
import { useApi } from "@/lib/useApi";
import { Select } from "@/components/ui";
import { Loading, PersonKpis, periodOptions, thisMonth } from "./common";

export default function MyKpis() {
  const [period, setPeriod] = useState(thisMonth());
  const { data, error } = useApi("/kpi/me", { period });
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">My KPIs</h2>
          <p className="text-sm text-white/55">Your own measures and targets for the period.</p>
        </div>
        <Select label="Period" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} options={periodOptions()} />
      </div>
      <Loading data={data} error={error} />
      <PersonKpis data={data} />
    </div>
  );
}
