import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import Pager, { PAGE_SIZES } from "@/components/ui/Pager";
import { exportUrl } from "@/lib/api";
import SwipeRow from "@/components/ui/SwipeRow";
import { reloadAllApis } from "@/lib/useApi";
import { usePullToRefresh } from "@/lib/pullToRefresh";
import { Empty } from "@/components/ui";
import PageLoad from "@/components/ui/motion/PageLoad";
import InfoTip from "@/components/ui/InfoTip";
import { useListPop } from "@/components/ui/motion/AnimatedList";
import { SkeletonRows } from "@/components/ui/Skeleton";

/** Short values (money, counts, dates, codes) never wrap in a cell; long text still does. */
const SHORT = /^[\w$₱€£+\-–.,:/#%() ]{1,26}$/;
function cellClass(c, r) {
  if (c.nowrap || /\btext-(right|center)\b/.test(c.className || "")) return "whitespace-nowrap";
  if (c.render) return "";
  const v = r[c.key];
  return typeof v === "number" || (typeof v === "string" && SHORT.test(v)) ? "whitespace-nowrap" : "";
}

/** True on a phone-width screen (under 768 px), kept live. Tables become stacked cards there, so nothing scrolls sideways. */
function usePhone() {
  const q = "(max-width: 767.98px)";
  const [phone, setPhone] = useState(() => typeof window !== "undefined" && window.matchMedia?.(q).matches);
  useEffect(() => {
    const m = window.matchMedia?.(q);
    if (!m) return undefined;
    const on = () => setPhone(m.matches);
    on();
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return phone;
}

/** One row as a card: the first column is the title, the labelled columns are label and value pairs, and a column
 * without a label (the row's actions) sits at the bottom. */
function RowCard({ r, columns, onRowClick, swipe, pop }) {
  const [head, ...rest] = columns;
  const fields = rest.filter((c) => typeof c.label === "string" && c.label.trim());
  const actions = rest.filter((c) => !(typeof c.label === "string" && c.label.trim()));
  const cell = (c) => (c.render ? c.render(r) : String(r[c.key] ?? ""));
  const blank = (v) => v === "" || v == null || v === "-" || v === "–" || v === false;
  const body = (
    <>
      <div className="text-[15px] font-medium text-white">{cell(head)}</div>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-2.5">
        {fields.map((c) => {
          const v = cell(c);
          if (blank(v)) return null;
          return (
            <div key={c.key} className="min-w-0">
              <dt className="text-[12px] text-white/50">{c.label}</dt>
              <dd className="mt-0.5 break-words text-[14px] text-white/85">{v}</dd>
            </div>
          );
        })}
      </dl>
      {actions.length > 0 && <div className="mt-2.5 flex flex-wrap items-center justify-end gap-2">{actions.map((c) => <span key={c.key}>{cell(c)}</span>)}</div>}
    </>
  );
  const li = {
    onClick: onRowClick ? () => onRowClick(r) : undefined, tabIndex: onRowClick ? 0 : undefined,
    onKeyDown: onRowClick ? (e) => { if (e.key === "Enter" && e.target === e.currentTarget) onRowClick(r); } : undefined,
  };
  const tap = onRowClick ? "cursor-pointer active:bg-white/[0.04] focus-visible:bg-white/[0.05] focus-visible:outline-none" : "";
  if (swipe) {  // P18A: right and left swipes with their own actions (approvals)
    return <SwipeRow {...li} right={swipe.right} left={swipe.left} hint={swipe.hint} className={`${tap} ${pop?.className || ""}`} style={pop?.style} innerClassName="px-4 py-3.5">{body}</SwipeRow>;
  }
  return <li {...li} className={`px-4 py-3.5 ${tap} ${pop?.className || ""}`} style={pop?.style}>{body}</li>;
}

/**
 * columns: [{ key, label, render?(row), className?, nowrap? }]  (nowrap: keep the cell on one line; text-right columns and short values already do)
 * exportDataset: name registered on the backend (PLT-12) to show CSV / Excel buttons.
 * totals: optional footer row, { [columnKey]: node }; the first column shows totalsLabel when it has no total.
 * hidden: optional Set of column keys to leave out (the Finance lists' Columns menu).
 * toolbar: optional node shown left of the export buttons.
 * swipeActions: optional `(row, index) => ({ right, left, hint }) | null`, phone only: the row can be swiped (see SwipeRow).
 * animateRows: rows pop in, staggered, the first time they show and when they arrive later (Animated List's
 *   `useListPop`; the Sign-off Desk queue). Light and Off: they just appear.
 * pager: server paging from usePagedApi ({ page, size, total, setPage, setSize }). Without it, long lists are paged in
 *   the browser (100 rows to a page by default), so no page renders hundreds of rows at once.
 */
export default function DataTable({ columns: allColumns, rows, loading, error, empty = "Nothing here yet.", exportDataset, onRowClick, rowKey = "id",
  totals, totalsLabel = "Total", hidden, toolbar, pager, swipeActions, animateRows }) {
  const columns = hidden ? allColumns.filter((c) => !hidden.has(c.key)) : allColumns;
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(PAGE_SIZES[PAGE_SIZES.length - 1]);  // lists paged in the browser show 100 rows a page
  const count = rows?.length || 0;
  useEffect(() => { if ((page - 1) * size >= count && page > 1) setPage(1); }, [count, page, size]);
  const shown = pager || !rows ? rows : rows.slice((page - 1) * size, page * size);
  const phone = usePhone();
  const pop = useListPop(animateRows && shown ? shown.map((r) => r[rowKey]) : []);
  const popOf = (r) => (animateRows ? pop(r[rowKey]) : undefined);
  usePullToRefresh(reloadAllApis, { priority: 0 });  // P18A: pull down on a phone reloads the page's lists (a page's own handler wins)
  return (
    <div className="card">
      {(exportDataset || toolbar) && (
        <div className="flex items-center justify-end gap-2 border-b border-white/[0.06] px-4 py-2.5">
          {toolbar && <div className="mr-auto flex flex-wrap items-center gap-2">{toolbar}</div>}
          {exportDataset && ["csv", "xlsx"].map((f) => (
            <a key={f} href={exportUrl(exportDataset, f)} target="_blank" rel="noreferrer"
               className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 [@media(pointer:coarse)]:min-h-11 text-xs font-semibold text-white/60 transition hover:bg-white/5 hover:text-white">
              <Download size={13} /> {f === "csv" ? "CSV" : "Excel"}
            </a>
          ))}
        </div>
      )}
      {/* focusable so keyboard users can scroll wide tables (axe scrollable-region-focusable) */}
      {phone && shown?.length > 0 && (
        <ul aria-label="Rows" className="divide-y divide-white/[0.06]">
          {shown.map((r, i) => <RowCard key={r[rowKey]} r={r} columns={columns} onRowClick={onRowClick} swipe={swipeActions?.(r, i)} pop={popOf(r)} />)}
          {totals && (
            <li className="bg-white/[0.03] px-4 py-3.5 text-[14px] font-semibold text-white">
              {totalsLabel}: {columns.slice(1).filter((c) => totals[c.key] != null).map((c) => <span key={c.key} className="ml-3 whitespace-nowrap">{c.label} {totals[c.key]}</span>)}
            </li>
          )}
        </ul>
      )}
      {/* a phone shows cards, and with no rows only the empty state below (no bare header row) */}
      {!phone && <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="sticky top-0 z-10 border-b border-white/[0.06] bg-ink-800 text-xs uppercase tracking-wide text-white/55">
              {columns.map((c) => (
                <th key={c.key} className={`whitespace-nowrap px-4 py-3 font-semibold ${c.className || ""}`}>
                  {c.label}
                  {typeof c.label === "string" && c.info !== false && <InfoTip label={c.label} text={c.info || undefined} size={12} className="ml-1 normal-case" />}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown?.map((r) => (
              <tr key={r[rowKey]} onClick={onRowClick ? () => onRowClick(r) : undefined} style={popOf(r)?.style}
                  tabIndex={onRowClick ? 0 : undefined}
                  onKeyDown={onRowClick ? (e) => { if (e.key === "Enter" && e.target === e.currentTarget) onRowClick(r); } : undefined}
                  className={`border-b border-white/[0.04] last:border-0 ${onRowClick ? "cursor-pointer hover:bg-white/[0.03] focus-visible:bg-white/[0.05] focus-visible:outline-none" : ""} ${popOf(r)?.className || ""}`}>
                {columns.map((c) => (
                  <td key={c.key} className={`px-4 py-3 align-middle tabular-nums text-white/80 ${cellClass(c, r)} ${c.className || ""}`}>
                    {c.render ? c.render(r) : String(r[c.key] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
          {totals && rows?.length > 0 && (
            <tfoot>
              <tr className="bg-white/[0.03] font-semibold text-white">
                {columns.map((c, i) => (
                  <td key={c.key} className={`whitespace-nowrap px-4 py-3 tabular-nums ${c.className || ""}`}>
                    {totals[c.key] ?? (i === 0 ? totalsLabel : "")}
                  </td>
                ))}
              </tr>
            </tfoot>
          )}
        </table>
      </div>}
      {pager ? <Pager label={exportDataset || "List"} page={pager.page} size={pager.size} total={pager.total}
                      onPage={pager.setPage} onSize={pager.setSize} />
        : <Pager label={exportDataset || "List"} page={page} size={size} total={count} onPage={setPage} onSize={(s) => { setSize(s); setPage(1); }} />}
      {/* P21 H2: the shape of the list at once; a Lattice Loader with a clock joins it once the load passes 600 ms */}
      {loading && !rows && <div className="relative"><SkeletonRows rows={6} columns={phone ? 0 : Math.min(columns.length, 6)} /><PageLoad overlay /></div>}
      {error && <p role="alert" className="px-4 py-6 text-sm text-red-300">{error}</p>}
      {!loading && !error && rows?.length === 0 && <Empty>{empty}</Empty>}
    </div>
  );
}
