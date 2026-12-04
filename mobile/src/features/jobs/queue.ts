// What a work order looks like while some of its writes are still in the offline queue (MOB-05). Pure functions, so
// the screens and the tests share one rule: queued writes for a job are applied in order, so the newest queued step
// decides what the engineer sees ("On site" once a check-in waits to sync, even before the server knows).
import type { OutboxItem } from "@/lib/outbox";

export type JobStep = "en_route" | "check_in" | "report" | "photo";

export const groupFor = (workOrderId: string) => `wo:${workOrderId}`;

/** Which step a queued item belongs to, from its path (the outbox keeps the path it was submitted with). */
export function stepOf(item: Pick<OutboxItem, "path">): JobStep | null {
  if (/\/en-route$/.test(item.path)) return "en_route";
  if (/\/check-in$/.test(item.path)) return "check_in";
  if (/\/report\/photos$/.test(item.path)) return "photo";
  if (/\/report$/.test(item.path)) return "report";
  return null;
}

/** Queued (not yet sent) steps for one work order, in the order they will be sent. */
export function queuedSteps(items: OutboxItem[], workOrderId: string): { item: OutboxItem; step: JobStep }[] {
  const group = groupFor(workOrderId);
  return items
    .filter((i) => i.group === group && i.status !== "sent")
    .map((item) => ({ item, step: stepOf(item) }))
    .filter((x): x is { item: OutboxItem; step: JobStep } => x.step !== null);
}

/** The status to show: the server's, moved forward by any queued step that has not reached the server yet. */
export function effectiveStatus(serverStatus: string, queued: { step: JobStep }[]): string {
  const has = (s: JobStep) => queued.some((q) => q.step === s);
  if (has("report")) return "completed";
  if (has("check_in")) return "on_site";
  if (has("en_route")) return "en_route";
  return serverStatus;
}

export const hasQueued = (queued: { step: JobStep }[], step: JobStep) => queued.some((q) => q.step === step);

/** True when a queued step is waiting on a connection (not parked by the server). */
export function waitingOnConnection(queued: { item: OutboxItem }[]): boolean {
  return queued.some((q) => q.item.status === "waiting" || q.item.status === "sending");
}
