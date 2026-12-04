// Local date and time for job screens.
export const when = (iso: string) => new Date(iso).toLocaleString(undefined, {
  weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
});

/** Today card line. /service/me/jobs caps the list (250), so prefer the server's total, else say "250+" at the cap. */
export const JOBS_LIST_CAP = 250;
export function workOrdersLine(d: { work_orders?: unknown[]; work_orders_total?: number }): string {
  const shown = d.work_orders?.length ?? 0;
  if (d.work_orders_total == null && shown >= JOBS_LIST_CAP) return `${JOBS_LIST_CAP}+ work orders`;
  const n = d.work_orders_total ?? shown;
  return `${n.toLocaleString()} work order${n === 1 ? "" : "s"}`;
}
