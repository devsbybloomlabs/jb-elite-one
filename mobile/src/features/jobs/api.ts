// Engineer work orders (MOB-03). Reads use the cached GET so the list works offline; every write goes through the
// outbox with the job's group, so en route, check-in and the report replay in the order they were made (MOB-05).
import { FilePart, request } from "@/lib/api";
import { cachedGet, outbox, OutboxItem } from "@/lib/outbox";
import { groupFor } from "./queue";
import type { ReportBody } from "./report";

export type Ticket = { id: string; number: string; subject: string; status: string; priority: string; customer_name?: string };

export type WorkOrder = {
  id: string; number: string; type: "repair" | "pm" | "install"; status: string; customer_code: string; customer_name: string;
  subject?: string; notes?: string | null; serial_no?: string | null; model?: string | null;
  scheduled_start: string; scheduled_end?: string | null; ticket_id?: string | null; ticket_number?: string | null;
  report_id?: string | null; checkin?: { offline?: { received_at?: string } | null; at: string; in_radius: boolean | null; distance_m: number | null } | null;
  engineer: { id: string; name: string };
};

export type Report = { id: string; number: string; findings: string; actions: string; fixed: boolean; severity: string;
  parts_used: { sku: string; qty: number; description?: string }[]; photos?: unknown[]; created_at: string;
  offline?: { captured_at?: string; received_at?: string } | null };

export type WorkOrderDetail = WorkOrder & {
  customer: { code: string; name: string; address?: string | null; lat?: number | null; lng?: number | null } | null;
  ticket: { number: string; subject: string; status: string; priority: string } | null;
  report: Report | null;
  machine: { serial_no: string; model?: string | null; site?: string | null } | null;
};

export type MyJobs = { tickets: Ticket[]; work_orders: WorkOrder[] };
export type Part = { sku: string; description: string; available: number };

export const loadMyJobs = () => cachedGet<MyJobs>("/service/me/jobs");
export const loadJob = (id: string) => cachedGet<WorkOrderDetail>(`/service/work-orders/${id}`);

const QUEUE_WAIT_MS = 8000; // how long a tap waits for an answer before saying "will sync"

export function queueEnRoute(id: string) {
  return outbox.submit({ label: "En route", group: groupFor(id), path: `/service/work-orders/${id}/en-route` }, QUEUE_WAIT_MS);
}

export function queueCheckIn(id: string, photo: FilePart, at: { lat: number; lng: number; accuracy_m: number | null }) {
  return outbox.submit({ label: "Check in", group: groupFor(id), path: `/service/work-orders/${id}/check-in`,
    form: { photo, lat: at.lat, lng: at.lng, accuracy_m: at.accuracy_m } }, QUEUE_WAIT_MS);
}

export function queueReport(id: string, body: ReportBody) {
  return outbox.submit({ label: "After-work report", group: groupFor(id), path: `/service/work-orders/${id}/report`, json: body },
    QUEUE_WAIT_MS);
}

export function queueReportPhoto(id: string, photo: FilePart) {
  return outbox.submit({ label: "Report photo", group: groupFor(id), path: `/service/work-orders/${id}/report/photos`,
    form: { photo } }, QUEUE_WAIT_MS);
}

/** Part search for the report form; needs a connection (offline, type the SKU instead). */
export async function searchParts(q: string): Promise<Part[]> {
  const { data } = await request<{ items: Part[] }>(`/inventory/items?q=${encodeURIComponent(q)}&limit=20`);
  return data.items.map((p) => ({ sku: p.sku, description: p.description, available: p.available }));
}

/** What to say after a write: sent, saved offline, or refused by the server. */
export function outcomeText(item: OutboxItem): { tone: "ok" | "info" | "error"; text: string } {
  if (item.status === "sent") return { tone: "ok", text: `${item.label} saved` };
  if (item.status === "parked") return { tone: "error", text: `${item.label} was refused: ${item.error ?? "see Pending sync"}` };
  return { tone: "info", text: `${item.label}: Saved offline, will sync` };
}
