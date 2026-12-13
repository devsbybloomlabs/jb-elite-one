/**
 * Team (P26F, Squadzip's team dashboards): Ranking (points per key activity), the Sales x Activity matrix (target
 * achievement against activity points, four groups) and the Monitoring sheet (planned itinerary against what was
 * done). HR and team managers only, scoped like the Day check. Each tab exports Excel or CSV.
 */
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Alert, Empty, Input, PageHeader, Select } from "@/components/ui";
import ExportButtons from "@/components/ui/ExportButtons";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { companyToday, fmtTime } from "@/lib/format";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";

const TABS = [["ranking", "Ranking"], ["matrix", "Matrix"], ["monitoring", "Monitoring sheet"]];
const PERIODS = [{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }];
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The row of links shared with the Day check page. */
export function TeamTabs({ active }) {
  return (
    <TabRow as="div" plain role="navigation" aria-label="Team views" className="mb-5">
      <Link to="/team/day-check" className={tabClass(active === "day")}>Day check</Link>
      {TABS.map(([k, label]) => <Link key={k} to={`/team/${k}`} className={tabClass(active === k)}>{label}</Link>)}
    </TabRow>
  );
}

function Ranking({ data }) {
  const [all, setAll] = useState(false);
  const max = Math.max(1, ...data.rows.map((r) => r.points));
  if (!data.rows.length) return <Empty>No people in your view yet.</Empty>;
  const rows = all ? data.rows : data.rows.slice(0, 25);
  return (
    <>
    <ol className="grid gap-2" data-testid="ranking-list">
      {rows.map((r) => (
        <li key={r.user_id} className="grid items-center gap-x-4 gap-y-1 rounded-2xl bg-ink-800 p-4 md:grid-cols-[40px_220px_1fr_150px]">
          <span className={`text-[22px] font-bold tabular-nums ${r.rank <= 3 ? "text-jb-soft" : "text-white/55"}`}>{r.rank}</span>
          <span className="min-w-0"><span className="block truncate text-[16px] font-semibold text-white">{r.name}</span><span className="text-[13px] text-white/55">{r.department}</span></span>
          <span className="min-w-0">
            <span className="block h-2 rounded-full bg-white/[0.06]"><span className="block h-2 rounded-full bg-jb" style={{ width: `${(100 * r.points) / max}%` }} /></span>
            <span className="mt-1 block text-[13px] text-white/55">{plural(r.breakdown.report, "report")} · {plural(r.breakdown.story, "story", "stories")} · {plural(r.breakdown.visit, "visit")} · {plural(r.breakdown.quote, "quote")} · {plural(r.breakdown.po, "PO")}</span>
          </span>
          <span className="text-right"><span className="text-[22px] font-bold tabular-nums text-white">{r.points}</span> <span className="text-[13px] text-white/55">points</span></span>
        </li>
      ))}
    </ol>
    {data.rows.length > 25 && <button type="button" onClick={() => setAll((a) => !a)} className="mt-3 min-h-11 text-[14px] font-semibold text-white/65 hover:text-white">{all ? "Show the top 25" : `Show all ${data.rows.length}`}</button>}
    </>
  );
}

const GROUP_HELP = {
  "Quota achievers": "High activity, target met. Keep the support steady and recognise it.",
  "Ineffective hard workers": "Lots of activity, target missed. Look at skills, loss reasons and account mix.",
  "Low effort, high achievers": "Little activity, target met. Check the quota, the accounts and whether it can be repeated before celebrating.",
  "Underutilized": "Low activity and target missed. Compare plan with what was done, then coach.",
};
const CELLS = [["Low effort, high achievers", "Quota achievers"], ["Underutilized", "Ineffective hard workers"]];

function Matrix({ data }) {
  const by = useMemo(() => { const m = {}; data.rows.forEach((r) => { if (r.group) (m[r.group] ||= []).push(r); }); return m; }, [data]);
  const none = data.rows.filter((r) => !r.group);
  return (
    <div>
      <p className="mb-3 text-[14px] text-white/65">
        Up is target achieved (split at {data.target_split_pct}%), right is activity points (split at {data.activity_split} for this period). Only people with a sales target are placed.
      </p>
      <div className="grid gap-3 sm:grid-cols-2" data-testid="matrix">
        {CELLS.flat().map((g) => (
          <section key={g} aria-label={g} className="rounded-2xl bg-ink-800 p-4">
            <h3 className="text-[16px] font-semibold text-white">{g} <span className="text-white/50">{(by[g] || []).length}</span></h3>
            <p className="mt-1 text-[13px] text-white/55">{GROUP_HELP[g]}</p>
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {(by[g] || []).map((r) => (
                <li key={r.user_id} className="rounded-full bg-white/[0.07] px-3 py-1 text-[13.5px] text-white/90">{r.name} <span className="text-white/50">{r.points} pts · {r.attainment_pct}%</span></li>
              ))}
              {!(by[g] || []).length && <li className="text-[13px] text-white/45">Nobody</li>}
            </ul>
          </section>
        ))}
      </div>
      {none.length > 0 && <p className="mt-3 text-[13px] text-white/50">Not placed (no sales target): {none.length} people.</p>}
    </div>
  );
}

function Monitoring({ data }) {
  if (!data.rows.length) return <Empty>Nothing planned or done in this range.</Empty>;
  return (
    <div>
      <p className="mb-3 text-[14px] text-white/65">
        {data.totals.done} of {data.totals.planned} planned items done · {data.totals.stories} stories and reports · {data.totals.visits} visits.
      </p>
      <ul className="grid gap-2">
        {data.rows.map((r) => (
          <li key={`${r.date}-${r.user_id}`} className="grid items-center gap-x-4 gap-y-1 rounded-2xl bg-ink-800 p-4 md:grid-cols-[110px_200px_1fr_1fr]" data-testid="monitoring-row">
            <span className="text-[14px] tabular-nums text-white/65">{r.date}</span>
            <span className="min-w-0"><span className="block truncate text-[15px] font-semibold text-white">{r.name}</span><span className="text-[13px] text-white/55">{r.department}</span></span>
            {r.gap === "No record" ? <span className="text-[14px] font-semibold text-amber-300 md:col-span-2" data-testid="monitoring-no-record">No record: no plan, no post and no clock-in</span> : <>
            <span className="text-[14px] text-white/85">Planned {r.planned}, done {r.done}{r.open > 0 && <span className="text-amber-300">, {r.open} not done</span>}
              <span className="block text-[13px] text-white/55">Plan {r.submitted === "Yes" ? "submitted" : "not submitted"}</span></span>
            <span className="text-[14px] text-white/85">{plural(r.stories, "story", "stories")}, {plural(r.visits, "visit")}
              <span className="block text-[13px] text-white/55">{r.clock_in ? `In ${fmtTime(r.clock_in)}` : "No clock-in"}{r.clock_out ? `, out ${fmtTime(r.clock_out)}` : ""}</span></span></>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Team() {
  const { view = "ranking" } = useParams();
  const tab = TABS.some(([k]) => k === view) ? view : "ranking";
  const [days, setDays] = useState("30");
  const monitoring = tab === "monitoring";
  const [start, setStart] = useState(() => companyToday(6));
  const [end, setEnd] = useState(() => companyToday());
  const params = monitoring ? { start, end } : { days: Number(days) };
  const { data, error, loading } = useApi(monitoring ? "/activity/monitoring" : "/activity/ranking", params);
  return (
    <div className="mx-auto max-w-[1000px] pb-16">
      <PageHeader title={TABS.find(([k]) => k === tab)[1]} info={tab === "monitoring" ? "monitoring sheet" : tab === "matrix" ? "sales x activity matrix" : "ranking"}
        sub="Your team's activity at a glance, from the posts, itineraries and sales records people already make."
        actions={data && <ExportButtons path={monitoring ? "/activity/monitoring/export" : tab === "matrix" ? "/activity/matrix/export" : "/activity/ranking/export"} params={params} />} />
      <TeamTabs active={tab} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        {monitoring ? (
          <>
            <Input label="From" type="date" value={start} max={end} onChange={(e) => e.target.value && setStart(e.target.value)} className="w-44" hint="Up to 31 days" />
            <Input label="To" type="date" value={end} max={companyToday()} onChange={(e) => e.target.value && setEnd(e.target.value)} className="w-44" />
          </>
        ) : <Select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)} options={PERIODS} className="w-48" />}
      </div>
      {error && <Alert>{error}</Alert>}
      {loading && !data && <SkeletonRows rows={4} label="Loading" />}
      {data && tab === "ranking" && <Ranking data={data} />}
      {data && tab === "matrix" && <Matrix data={data} />}
      {data && monitoring && <Monitoring data={data} />}
    </div>
  );
}
