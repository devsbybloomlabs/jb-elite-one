/**
 * Team activity panels (P11, Squadzip's activity dashboards; KPI-01): posts and comments per day, and the most used
 * ziptags. Palette validated for the dark surface (posts #1F99DD, comments #D18A2A; CVD and contrast pass).
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "@/lib/useApi";
import { tagHref } from "@/components/feed/StoryCard";
import { useChartColors } from "@/lib/theme";
import InfoTip from "@/components/ui/InfoTip";

const SERIES = [{ key: "posts", label: "Posts", color: "#1F99DD" }, { key: "comments", label: "Comments", color: "#D18A2A" }];
const AXIS = "rgba(255,255,255,0.45)";
const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-PH", { month: "short", day: "numeric" });

function Tip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="rounded-xl bg-ink-700 px-3 py-2 text-[13px] shadow-2xl" data-overlay="true"> {/* taste-skill-ignore: floating overlay */}
      <p className="font-semibold text-white">{day(d.date)}</p>
      {SERIES.map((s) => (
        <p key={s.key} className="flex items-center gap-2 text-white/85">
          <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: s.color }} />{s.label} {d[s.key]}
        </p>
      ))}
    </div>
  );
}

function Legend() {
  return (
    <ul className="flex gap-4 text-[13px] text-white/75" aria-label="Legend">
      {SERIES.map((s) => (
        <li key={s.key} className="flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-4 rounded" style={{ background: s.color }} />{s.label}</li>
      ))}
    </ul>
  );
}

export default function ActivityCharts({ days: initial = 30 }) {
  const cc = useChartColors();
  const [days, setDays] = useState(initial);
  const [table, setTable] = useState(false);
  const { data } = useApi("/activity/stats", { days });
  const max = Math.max(1, ...(data?.top_tags || []).map((t) => t.count));
  return (
    <section aria-label="Team activity" className="rounded-[20px] bg-ink-800 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-1 text-[17px] font-semibold text-white">Team activity <InfoTip label="Team activity" /></h2>
        <div className="flex items-center gap-1" role="group" aria-label="Period">
          {[7, 30, 90].map((d) => (
            <button key={d} type="button" aria-pressed={days === d} onClick={() => setDays(d)}
                    className={`rounded-full px-3 py-1.5 text-[13px] font-semibold transition ${days === d ? "bg-white/[0.1] text-white" : "text-white/60 hover:text-white"}`}>
              {d} days
            </button>
          ))}
          <button type="button" onClick={() => setTable((t) => !t)} aria-pressed={table}
                  className="ml-2 rounded-full px-3 py-1.5 text-[13px] font-semibold text-white/60 hover:text-white">{table ? "Show chart" : "Show table"}</button>
        </div>
      </div>
      <div className="mt-5 grid gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-1 text-[15px] font-semibold text-white">Posts and comments per day <InfoTip label="Posts and comments per day" /></h3>
            <Legend />
          </div>
          {table ? (
            <div className="max-h-64 overflow-auto" tabIndex={0} role="region" aria-label="Posts and comments per day, table">
              <table className="w-full text-left text-[13px]">
                <thead><tr className="text-white/55"><th className="py-1 font-medium">Day</th><th className="py-1 text-right font-medium">Posts</th><th className="py-1 text-right font-medium">Comments</th></tr></thead>
                <tbody>{(data?.per_day || []).map((r) => (
                  <tr key={r.date} className="text-white/85"><td className="py-1">{day(r.date)}</td><td className="py-1 text-right tabular-nums">{r.posts}</td><td className="py-1 text-right tabular-nums">{r.comments}</td></tr>
                ))}</tbody>
              </table>
            </div>
          ) : (
            <div className="h-72" role="img" aria-label={`Posts and comments per day over the last ${days} days`}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data?.per_day || []} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="date" tickFormatter={day} stroke={AXIS} fontSize={11} tickLine={false} axisLine={false} minTickGap={24} />
                  <YAxis allowDecimals={false} stroke={AXIS} fontSize={11} tickLine={false} axisLine={false} width={48} />
                  <Tooltip content={<Tip />} cursor={{ stroke: "rgba(255,255,255,0.25)", strokeWidth: 1 }} />
                  {SERIES.map((s) => (
                    <Line key={s.key} type="linear" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} dot={false}
                          activeDot={{ r: 4, stroke: cc.ring, strokeWidth: 2 }} isAnimationActive={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
        <div className="min-w-0">
          <h3 className="mb-3 flex items-center gap-1 text-[15px] font-semibold text-white">Most used tags <InfoTip label="Most used tags" /></h3>
          {!data?.top_tags?.length && <p className="text-[14px] text-white/55">No tags used in this period.</p>}
          <ol className="grid gap-1.5">
            {(data?.top_tags || []).map((t) => (
              <li key={t.slug}>
                <Link to={tagHref(t.slug)} title={`${t.label}: ${t.count} posts`}
                      className="group grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-3 rounded-lg px-1 py-1 hover:bg-white/[0.04]">
                  <span className="truncate text-[13px] text-white/85 group-hover:text-white">{t.type === "activity" ? `#${t.label}` : t.label}</span>
                  <span className="h-2 rounded-r-[4px] bg-jb" style={{ width: `${Math.max(2, (100 * t.count) / max)}%` }} />
                  <span className="text-[13px] font-semibold tabular-nums text-white">{t.count}</span>
                </Link>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
