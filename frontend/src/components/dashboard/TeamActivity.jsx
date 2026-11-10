import { Plus } from "lucide-react";

const DOT = { "In progress": "bg-jb", Completed: "bg-white", Pending: "bg-rose-400" };

export default function TeamActivity({ rows, onRowClick }) {
  return (
    <section className="card rise p-5" style={{ animationDelay: "240ms" }} aria-label="Team activity">
      <div className="flex items-center justify-between">
        <h2 className="card-title">Team activity</h2>
        <button aria-label="Add activity" className="grid h-7 w-7 place-items-center rounded-full bg-white/10 transition hover:bg-white/20"><Plus size={14} /></button>
      </div>
      <ul className="mt-4 space-y-4">
        {rows.map((r) => (
          <li
            key={r.name}
            tabIndex={0}
            onClick={() => onRowClick?.("/contacts")}
            onKeyDown={(e) => e.key === "Enter" && onRowClick?.("/contacts")}
            className="flex cursor-pointer items-center gap-3 rounded-lg hover:bg-white/5 focus-visible:bg-white/5"
          >
            <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-jb/20 text-sm font-bold text-jb-soft">{r.name[0]}</div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold">{r.name}</p>
              <p className="truncate text-xs text-white/45">{r.task}</p>
            </div>
            <span className="hidden text-xs text-white/40 sm:block">{r.when}</span>
            <span className="flex w-28 items-center justify-end gap-2 text-sm">
              {r.status}
              <span className={`h-1.5 w-1.5 rounded-full ${DOT[r.status] ?? "bg-white/40"}`} />
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
