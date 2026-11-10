import { Plus } from "lucide-react";
import { money } from "@/lib/format";

export default function Transactions({ rows, onRowClick }) {
  return (
    <section className="card card-glow rise p-5" style={{ animationDelay: "180ms" }} aria-label="Operational metrics and transactions">
      <div className="relative flex items-start justify-between">
        <div>
          <h2 className="card-title">Operational metrics<br className="sm:hidden" /> and transactions</h2>
          <p className="card-sub">Recent large payments</p>
        </div>
        <button className="flex items-center gap-2 text-sm font-medium transition hover:text-jb-soft">
          Add metrics
          <span className="grid h-7 w-7 place-items-center rounded-full bg-white/10"><Plus size={14} /></span>
        </button>
      </div>
      <table className="relative mt-6 w-full text-left text-sm">
        <thead className="text-xs text-white/40">
          <tr>
            <th className="pb-3 font-normal">Company</th>
            <th className="pb-3 font-normal">Payment</th>
            <th className="pb-3 text-right font-normal">Time</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr
              key={t.company}
              tabIndex={0}
              onClick={() => onRowClick?.("/deals")}
              onKeyDown={(e) => e.key === "Enter" && onRowClick?.("/deals")}
              className="cursor-pointer border-t border-dashed border-white/15 hover:bg-white/5 focus-visible:bg-white/5"
            >
              <td className="py-3.5 font-medium">{t.company}</td>
              <td className="py-3.5 font-semibold">{money(t.amount)}</td>
              <td className="py-3.5 text-right text-white/55">
                {t.when}
                <span
                  aria-label={t.trend === "up" ? "Up" : "Down"}
                  className={`ml-3 inline-block align-middle text-[10px] ${t.trend === "up" ? "text-jb-soft" : "text-rose-400"}`}
                >
                  {t.trend === "up" ? "▲" : "▼"}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
