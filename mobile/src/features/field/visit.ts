// Visit rules for the phone: how queued writes change what the rep sees, the site note after a check-in, and dates.
// Pure on purpose (no React Native imports) so it can be unit tested.
import type { OutboxItem } from "../../lib/outbox";

export type Visit = {
  id: string;
  number?: string;
  customer_name: string;
  customer_code?: string;
  status: "planned" | "checked_in" | "completed" | "cancelled" | string;
  planned_at?: string | null;
  purpose?: string | null;
  checkin?: { offline?: { captured_at?: string; received_at?: string } | null; at?: string; distance_m?: number | null; in_radius?: boolean | null; radius_m?: number; accuracy_m?: number | null } | null;
  notes?: string | null;
  recording?: unknown;
  minutes?: { summary?: string } | null;
  minutes_status?: string;
  cancel_reason?: string | null;
  offline?: { captured_at?: string; received_at?: string; flags?: string[] } | null; // P20: sent offline, delivered later
};

export type PendingWrite = Pick<OutboxItem, "id" | "label" | "path" | "status" | "error" | "json">;

export const visitGroup = (id: string) => `visit:${id}`;

/**
 * What the rep should see while writes are still queued. Items apply in order, and a parked item stops the rest
 * (the outbox does the same), so the screen never shows a state the server has not accepted in sequence.
 */
export function overlayVisit(visit: Visit, pending: PendingWrite[]) {
  let status = visit.status;
  let notes = visit.notes ?? null;
  let recordingQueued = false;
  for (const w of pending) {
    if (w.status === "parked") break;
    if (w.path.endsWith("/check-in") && status === "planned") status = "checked_in";
    else if (w.path.endsWith("/check-out") && status === "checked_in") status = "completed";
    else if (w.path.endsWith("/cancel") && status === "planned") status = "cancelled";
    else if (w.path.endsWith("/notes") && (status === "checked_in" || status === "completed")) {
      const text = (w.json as { notes?: string } | undefined)?.notes;
      if (text) notes = text;
    } else if (w.path.endsWith("/recording") && (status === "checked_in" || status === "completed")) recordingQueued = true;
  }
  return { status, notes, recordingQueued };
}

/** Inline error for the notes editor, or null. Mirrors the server's 3..20000 character rule. */
export function validateNotes(text: string): string | null {
  const t = text.trim();
  if (t.length < 3) return "Write at least 3 characters";
  if (t.length > 20000) return "Keep notes under 20,000 characters";
  return null;
}

/** Inline error for a cancellation reason, or null. */
export function validateCancelReason(text: string): string | null {
  return text.trim().length < 3 ? "Say why the visit is cancelled (at least 3 characters)" : null;
}

/** 340 -> "340 m", 1520 -> "1.5 km". */
export function formatDistance(m: number): string {
  if (m < 1000) return `${Math.round(m)} m`;
  return `${(m / 1000).toFixed(m < 10_000 ? 1 : 0)} km`;
}

export type Note = { tone: "ok" | "info" | "warn"; text: string };

/** The site line under a check-in: at site, outside the radius (flagged, still allowed), or no map pin yet. */
export function siteNote(checkin: Visit["checkin"]): Note | null {
  if (!checkin) return null;
  const { in_radius: inside, distance_m: dist, radius_m: radius } = checkin;
  if (inside === true) return { tone: "ok", text: dist != null ? `At the customer site, about ${formatDistance(dist)} away` : "At the customer site" };
  if (inside === false) {
    const r = radius ? formatDistance(radius) : "the check-in radius";
    return { tone: "warn", text: `Outside ${r}${dist != null ? ` (about ${formatDistance(dist)} away)` : ""}. Flagged for review.` };
  }
  return { tone: "info", text: "Position saved. This customer has no map pin yet." };
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const two = (n: number) => String(n).padStart(2, "0");

/** "Dec 5, 2026 14:30" in the phone's local time. */
export function formatWhen(iso?: string | null): string {
  if (!iso) return "No date set";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "No date set";
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()} ${two(d.getHours())}:${two(d.getMinutes())}`;
}

export const STATUS_LABEL: Record<string, string> = {
  planned: "Planned", checked_in: "Checked in", completed: "Completed", cancelled: "Cancelled",
};

/** Sorts planned visits soonest first, then everything else most recent first. */
export function sortVisits<T extends { status: string; planned_at?: string | null }>(items: T[]): { planned: T[]; recent: T[] } {
  const time = (v: T) => (v.planned_at ? new Date(v.planned_at).getTime() : 0);
  const planned = items.filter((v) => v.status === "planned").sort((a, b) => time(a) - time(b));
  const recent = items.filter((v) => v.status !== "planned").sort((a, b) => time(b) - time(a));
  return { planned, recent };
}
