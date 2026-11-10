import { ClipboardCheck, Settings2 } from "lucide-react";

export function ReportsCard({ pending }) {
  return (
    <section className="card rise p-5" style={{ animationDelay: "200ms" }} aria-label="Reports">
      <h2 className="card-title">Check reports</h2>
      <p className="card-sub">{pending} reports are pending review</p>
      <div className="mt-4 flex items-end justify-between gap-3">
        <button className="rounded-2xl bg-black px-5 py-4 text-sm font-semibold transition hover:bg-jb hover:text-black active:scale-95">
          Check
        </button>
        <div className="grid h-16 flex-1 place-items-center rounded-2xl bg-gradient-to-t from-jb/40 to-transparent">
          <ClipboardCheck size={30} className="text-white/80" aria-hidden />
        </div>
      </div>
    </section>
  );
}

export function Goals({ goals }) {
  return (
    <section className="card rise p-5" style={{ animationDelay: "260ms" }} aria-label="Progress of goals">
      <div className="flex items-center justify-between">
        <h2 className="card-title">Progress of goals</h2>
        <span className="grid h-7 w-7 place-items-center rounded-full bg-white/10"><Settings2 size={14} /></span>
      </div>
      <div className="mt-4 flex justify-between text-xs text-white/40"><span>Goal</span><span>Progress</span></div>
      <ul className="mt-3 space-y-4">
        {goals.map((g) => (
          <li key={g.label}>
            <div className="flex justify-between text-sm"><span>{g.label}</span><span className="font-semibold">{g.progress}%</span></div>
            <div className="mt-2 h-[3px] rounded-full bg-white/10" role="progressbar" aria-valuenow={g.progress} aria-valuemin={0} aria-valuemax={100} aria-label={g.label}>
              <div className="h-full rounded-full bg-jb" style={{ width: `${g.progress}%`, transition: "width 1s cubic-bezier(0.22,1,0.36,1)" }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
