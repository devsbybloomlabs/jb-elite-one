import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { compactMoney, money } from "@/lib/format";

function Tip({ active, payload }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-full bg-ink-600 px-3 py-1 text-xs font-semibold shadow-lg">{money(payload[0].value)}</div>
  );
}

export default function WeeklyBars({ data, highlight }) {
  return (
    <section className="card rise p-5" style={{ animationDelay: "120ms" }} aria-label="Weekly revenue dynamics">
      <h2 className="card-title">Weekly<br />Revenue Dynamics</h2>
      <div className="mt-4 h-[250px]">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 0, left: -8, bottom: 0 }} barCategoryGap="22%">
            <defs>
              <linearGradient id="barGrey" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ffffff" stopOpacity="0.28" />
                <stop offset="100%" stopColor="#ffffff" stopOpacity="0.04" />
              </linearGradient>
            </defs>
            <XAxis dataKey="day" axisLine={false} tickLine={false} tick={{ fill: "rgba(255,255,255,0.45)", fontSize: 11 }} />
            <YAxis axisLine={false} tickLine={false} width={44} tickFormatter={compactMoney} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 11 }} />
            <Tooltip cursor={false} content={<Tip />} />
            <Bar dataKey="value" radius={[999, 999, 999, 999]} isAnimationActive>
              {data.map((d) => (
                <Cell key={d.day} fill={d.day === highlight ? "#1F99DD" : "url(#barGrey)"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
