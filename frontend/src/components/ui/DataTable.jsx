import { Download } from "lucide-react";
import { exportUrl } from "@/lib/api";
import { Empty } from "@/components/ui";

/**
 * columns: [{ key, label, render?(row), className? }]
 * exportDataset: name registered on the backend (PLT-12) to show CSV / Excel buttons.
 */
export default function DataTable({ columns, rows, loading, error, empty = "Nothing here yet.", exportDataset, onRowClick, rowKey = "id" }) {
  return (
    <div className="card">
      {exportDataset && (
        <div className="flex justify-end gap-2 border-b border-white/[0.06] px-4 py-2.5">
          {["csv", "xlsx"].map((f) => (
            <a key={f} href={exportUrl(exportDataset, f)} target="_blank" rel="noreferrer"
               className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-white/60 transition hover:bg-white/5 hover:text-white">
              <Download size={13} /> {f === "csv" ? "CSV" : "Excel"}
            </a>
          ))}
        </div>
      )}
      {/* focusable so keyboard users can scroll wide tables (axe scrollable-region-focusable) */}
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="border-b border-white/[0.06] text-xs uppercase tracking-wide text-white/40">
              {columns.map((c) => <th key={c.key} className={`px-4 py-3 font-semibold ${c.className || ""}`}>{c.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows?.map((r) => (
              <tr key={r[rowKey]} onClick={onRowClick ? () => onRowClick(r) : undefined}
                  tabIndex={onRowClick ? 0 : undefined}
                  onKeyDown={onRowClick ? (e) => { if (e.key === "Enter" && e.target === e.currentTarget) onRowClick(r); } : undefined}
                  className={`border-b border-white/[0.04] last:border-0 ${onRowClick ? "cursor-pointer hover:bg-white/[0.03] focus-visible:bg-white/[0.05] focus-visible:outline-none" : ""}`}>
                {columns.map((c) => (
                  <td key={c.key} className={`px-4 py-3 align-top text-white/80 ${c.className || ""}`}>
                    {c.render ? c.render(r) : String(r[c.key] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {loading && !rows && <Empty>Loading…</Empty>}
      {error && <p role="alert" className="px-4 py-6 text-sm text-red-300">{error}</p>}
      {!loading && !error && rows?.length === 0 && <Empty>{empty}</Empty>}
    </div>
  );
}
