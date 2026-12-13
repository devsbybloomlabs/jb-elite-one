/**
 * The one chart tooltip. Pass it to recharts as `content={<ChartTip ... />}`; recharts fills in active, payload and label.
 *  - title: string, or (payload, label) => string for the first line
 *  - rows: (payload, label) => [{ label?, value, color? }]; by default one row per series (name and value)
 * Raised surface, no border, theme tokens only, so it reads the same on every chart in light and dark.
 */
export default function ChartTip({ active, payload, label, title, rows }) {
  if (!active || !payload?.length) return null;
  const head = typeof title === "function" ? title(payload, label) : title ?? label;
  const lines = rows ? rows(payload, label) : payload.map((p) => ({ label: p.name, value: p.value, color: p.color || p.fill }));
  return (
    <div className="rounded-xl bg-ink-700 px-3 py-2 text-[13px] shadow-2xl" data-overlay="true"> {/* taste-skill-ignore: floating overlay */}
      {head != null && head !== "" && <p className="font-semibold text-white">{head}</p>}
      {lines.map((r, i) => (
        <p key={i} className="flex items-center gap-2 text-white/85">
          {r.color && <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: r.color }} />}
          {r.label != null && <span>{r.label}</span>}
          <span className="tabular-nums">{r.value}</span>
        </p>
      ))}
    </div>
  );
}
