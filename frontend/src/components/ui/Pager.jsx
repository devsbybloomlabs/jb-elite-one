/** Page controls under a list (P11.1): "1–50 of 1,234", previous and next, page size, and a page jump. */
import { ChevronLeft, ChevronRight } from "lucide-react";

export const PAGE_SIZES = [25, 50, 100];
const fmt = (n) => new Intl.NumberFormat("en-PH").format(n);

export default function Pager({ page, size, total, onPage, onSize, label = "List" }) {
  if (!total || total <= PAGE_SIZES[0]) return null;
  const pages = Math.max(1, Math.ceil(total / size));
  const from = (page - 1) * size + 1;
  const to = Math.min(total, page * size);
  const btn = "grid h-9 w-9 place-items-center rounded-full text-white/70 transition hover:bg-white/[0.08] hover:text-white disabled:pointer-events-none disabled:opacity-30";
  return (
    <nav aria-label={`${label} pages`} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-[13px] text-white/60">
      <p aria-live="polite"><span className="font-semibold text-white">{fmt(from)}–{fmt(to)}</span> of {fmt(total)}</p>
      <div className="flex items-center gap-2">
        <label className="flex items-center gap-2">
          <span>Rows</span>
          <select value={size} onChange={(e) => onSize(Number(e.target.value))}
                  className="cursor-pointer rounded-lg bg-white/[0.06] px-2 py-1.5 text-white focus:outline-none focus:ring-2 focus:ring-jb [&>option]:bg-ink-800">
            {PAGE_SIZES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <button type="button" className={btn} onClick={() => onPage(page - 1)} disabled={page <= 1} aria-label="Previous page"><ChevronLeft size={16} /></button>
        <label className="flex items-center gap-1.5">
          <span className="sr-only">Page</span>
          <input type="number" min={1} max={pages} value={page} aria-label={`Page, of ${pages}`}
                 onChange={(e) => { const v = Number(e.target.value); if (v >= 1 && v <= pages) onPage(v); }}
                 className="w-14 rounded-lg bg-white/[0.06] px-2 py-1.5 text-center text-white tabular-nums focus:outline-none focus:ring-2 focus:ring-jb" />
          <span>of {fmt(pages)}</span>
        </label>
        <button type="button" className={btn} onClick={() => onPage(page + 1)} disabled={page >= pages} aria-label="Next page"><ChevronRight size={16} /></button>
      </div>
    </nav>
  );
}
