import { compactMoney } from "@/lib/format";

export default function IncomeRing({ data }) {
  const r = 62, c = 2 * Math.PI * r;
  const lead = data.items[0];
  return (
    <section className="card rise p-5" style={{ animationDelay: "60ms" }} aria-label="Sources of income">
      <h2 className="card-title">Sources of income</h2>
      <p className="card-sub">{compactMoney(data.total)} revenue (MRR)</p>
      <div className="mt-3 flex items-center gap-4">
        <ul className="flex-1 space-y-2.5 text-sm">
          {data.items.map((it, i) => (
            <li key={it.name} className={`flex items-center gap-2 ${i === 0 ? "text-white" : "text-white/45"}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${i === 0 ? "bg-jb" : "bg-white/30"}`} />
              <span className="flex-1">{it.name}</span>
              <span className="text-xs">{it.pct}%</span>
            </li>
          ))}
        </ul>
        <div className="relative h-[150px] w-[150px] shrink-0">
          <svg viewBox="0 0 150 150" className="-rotate-90" role="img" aria-label={`${lead.name} is ${lead.pct}% of income`}>
            <circle cx="75" cy="75" r={r} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="5" />
            <circle
              cx="75" cy="75" r={r} fill="none" stroke="#1F99DD" strokeWidth="5" strokeLinecap="round"
              strokeDasharray={`${(lead.pct / 100) * c} ${c}`}
              style={{ transition: "stroke-dasharray 1s cubic-bezier(0.22,1,0.36,1)" }}
            />
          </svg>
          <div className="absolute inset-0 grid place-items-center text-2xl font-bold">{lead.pct}%</div>
        </div>
      </div>
    </section>
  );
}
