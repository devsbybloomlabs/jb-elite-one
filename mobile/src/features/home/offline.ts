// P20 offline first: what the phone shows for work that is still in the outbox, and the "Sent offline" note for work
// that arrived late. Pure functions (no React Native imports) so they are unit tested without a phone.
import type { OutboxItem } from "../../lib/outbox";
import type { Clock, Stop } from "./components";
import type { Post } from "./feed";

/** The server's `offline` block on a record that was captured without a connection and delivered later. */
export type OfflineInfo = { captured_at?: string; received_at?: string; age_s?: number; flags?: string[] } | null | undefined;

export const WAITING = "Waiting to send";

const clockTime = (iso: string) => new Date(iso).toLocaleTimeString("en-PH", { hour: "numeric", minute: "2-digit" });

/** "Sent offline, delivered 11:40 AM", or null for a record that was sent live. */
export function offlineNote(offline: OfflineInfo): string | null {
  if (!offline) return null;
  const at = offline.received_at;
  return at ? `Sent offline, delivered ${clockTime(at)}` : "Sent offline";
}

type Queued = Pick<OutboxItem, "id" | "label" | "path" | "status" | "json" | "form" | "captured_at" | "created_at" | "error" | "conflict">;

const when = (i: Queued) => i.captured_at || i.created_at;

/** Clock state with queued clock-in / clock-out applied in order (a parked one stops the rest, like the outbox). */
export function applyPendingClock(clock: Clock, items: Queued[]): { clock: Clock; waiting: boolean } {
  let c = clock;
  let waiting = false;
  for (const i of items) {
    if (i.path !== "/hr/me/clock") continue;
    if (i.status === "parked") break;
    const action = (i.json as { action?: string } | undefined)?.action ?? (i.form as { action?: string } | undefined)?.action;
    if (action === "in" && !c.time_in) c = { ...c, time_in: when(i), time_out: null, status: c.status ?? "present" };
    else if (action === "out" && c.time_in && !c.time_out) c = { ...c, time_out: when(i) };
    else continue;
    waiting = true;
  }
  return { clock: c, waiting };
}

/** Itinerary with queued visit check-outs, cancellations and task completions shown as done. */
export function applyPendingItinerary(stops: Stop[], items: Queued[]): { stops: Stop[]; done: number; waiting: Set<string> } {
  const waiting = new Set<string>();
  const out = stops.map((s) => {
    if (s.type === "entry") { // P23: an itinerary entry ticked or un-ticked on this phone (last queued change wins)
      let status: string | null = null;
      for (const i of items) {
        if (i.status !== "parked" && i.path === `/itinerary/${encodeURIComponent(s.id)}/status`) status = (i.json as { status?: string } | undefined)?.status ?? status;
      }
      if (!status || (status === "done") === s.done) return s;
      waiting.add(`${s.type}-${s.id}`);
      return { ...s, done: status === "done" };
    }
    if (s.done) return s;
    const hit = items.some((i) => i.status !== "parked" && (s.type === "visit"
      ? i.path === `/field/visits/${s.id}/check-out` || i.path === `/field/visits/${s.id}/cancel`
      : i.path.includes(`/tasks/${s.id}/`) && /(done|complete)/.test(i.path)));
    if (!hit) return s;
    waiting.add(`${s.type}-${s.id}`);
    return { ...s, done: true };
  });
  return { stops: out, done: out.filter((s) => s.done).length, waiting };
}

const prettyKey = (k: string) => (k.charAt(0).toUpperCase() + k.slice(1)).replace(/_/g, " ");

/** Queued stories and reports as feed posts, newest first, so the rep sees what they just wrote at once. */
export function pendingPosts<T extends Queued>(items: T[], actor: { id: string; name?: string }): { post: Post; item: T }[] {
  return items
    .filter((i) => i.path === "/activity/stories" && i.form)
    .map((item) => {
      const f = item.form as Record<string, unknown>;
      let answers: Record<string, string | string[]> = {};
      try { answers = f.answers ? JSON.parse(String(f.answers)) : {}; } catch { /* shown without the answers */ }
      const label = item.label.includes(":") ? item.label.split(":")[0] : null;
      const post: Post = {
        id: `pending:${item.id}`, kind: "story", at: when(item), visibility: "everyone", actor, tags: [], comment_count: 0,
        title: f.template_key ? label : null, body: f.body ? String(f.body) : null,
        report: f.template_key ? { fields: Object.entries(answers).filter(([, v]) => (Array.isArray(v) ? v.length : String(v).trim()))
          .map(([key, value]) => ({ key, label: prettyKey(key), value })) } : null,
        geo: typeof f.lat === "number" && typeof f.lng === "number" ? { lat: f.lat, lng: f.lng } : null,
      };
      return { post, item };
    })
    .sort((a, b) => b.post.at.localeCompare(a.post.at));
}
