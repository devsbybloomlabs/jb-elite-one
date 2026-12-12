// P23 itinerary helpers (SOP step 1 and the end-of-day check). Pure functions, no React Native imports, so they are
// unit tested without a phone. The server owns the list; what is still in the outbox is laid over it here.
import type { OutboxItem } from "../../lib/outbox";

export type Kind = "visit" | "meeting" | "activity";
export type Status = "planned" | "done" | "skipped" | "cancelled";

export type PlanItem = {
  id: string; source: "entry" | "visit" | "task"; kind: string; kind_label: string; title: string;
  customer_code?: string | null; customer_name?: string | null; location?: string | null;
  start?: string | null; end?: string | null; description?: string | null; status: Status | string; done: boolean;
  link?: string | null; pending?: boolean;  // pending: still on this phone, not yet on the server
};

export type Day = {
  date: string; today: string; editable: boolean; days_ahead: number; submitted_at?: string | null;
  updated_after_submit?: boolean; can_plan_visits?: boolean; items: PlanItem[]; done: number; total: number;
};

export type EodItem = { key: string; label: string; ok: boolean; count?: number; detail?: string; items?: { id: string; title: string }[]; link?: string; action?: string };
export type Eod = { date: string; enabled: boolean; open: number; items: EodItem[] };

export const KINDS: { key: Kind; label: string }[] = [
  { key: "visit", label: "Customer visit" }, { key: "meeting", label: "Meeting" }, { key: "activity", label: "Activity" },
];

type Queued = Pick<OutboxItem, "id" | "label" | "path" | "status" | "json">;

const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;

/** yyyy-mm-dd in the phone's own calendar. */
export function localISO(d: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Today and the next six days as chips. */
export function dayChips(today: string, count = 7): { date: string; label: string }[] {
  const [y, m, d] = today.split("-").map(Number);
  return Array.from({ length: count }, (_, n) => {
    const dt = new Date(y, m - 1, d + n);
    const label = n === 0 ? "Today" : n === 1 ? "Tomorrow"
      : `${dt.toLocaleDateString("en-PH", { weekday: "short" })} ${dt.getDate()}`;
    return { date: localISO(dt), label };
  });
}

export type Draft = { kind: Kind; title: string; customer_code: string; customer_name: string; location: string; start: string; end: string; description: string };
export const emptyDraft = (): Draft => ({ kind: "visit", title: "", customer_code: "", customer_name: "", location: "", start: "", end: "", description: "" });

/** The first thing wrong with a new item, in plain words, or null. */
export function validateDraft(d: Draft): string | null {
  if (d.kind === "visit" && !d.customer_code) return "Choose the customer you are visiting.";
  if (d.kind !== "visit" && !d.title.trim()) return "Give it a title.";
  const s = d.start.trim(), e = d.end.trim();
  if (s && !HHMM.test(s)) return "Write the start as 24-hour time, for example 09:30.";
  if (e && !HHMM.test(e)) return "Write the end as 24-hour time, for example 11:00.";
  if (s && e && e <= s) return "The end must be after the start.";
  return null;
}

/** The POST /itinerary body; empty fields are left out. */
export function entryBody(d: Draft, date: string): Record<string, string> {
  const b: Record<string, string> = { date, kind: d.kind };
  const add = (k: string, v: string) => { if (v.trim()) b[k] = v.trim(); };
  add("title", d.title); add("location", d.location); add("start", d.start); add("end", d.end); add("description", d.description);
  if (d.kind === "visit") add("customer_code", d.customer_code);
  return b;
}

export const groupFor = (date: string) => `itinerary:${date}`;
const statusMatch = (p: string) => /^\/itinerary\/([^/]+)\/status$/.exec(p);
const submitMatch = (p: string) => /^\/itinerary\/days\/([^/]+)\/submit$/.exec(p);

/** Server list with this phone's unsent changes on top: new items appear, ticks and skips apply, a queued submit counts. */
export function applyPendingDay(day: Day, queued: Queued[]): { items: PlanItem[]; submitted: boolean; waiting: Set<string>; done: number } {
  const live = queued.filter((q) => q.status !== "parked");
  const waiting = new Set<string>();
  const items: PlanItem[] = day.items.map((it) => {
    if (it.source !== "entry") return it;
    let status: string | null = null;
    for (const q of live) {
      const m = statusMatch(q.path);
      if (m && decodeURIComponent(m[1]) === it.id) status = (q.json as { status?: string } | undefined)?.status ?? status;
    }
    if (!status || status === it.status) return it;
    waiting.add(it.id);
    return { ...it, status, done: status === "done" };
  });
  for (const q of live) {
    if (q.path !== "/itinerary") continue;
    const b = (q.json || {}) as Record<string, string>;
    if (b.date !== day.date) continue;
    const kind = KINDS.find((k) => k.key === b.kind);
    const id = `pending:${q.id}`;
    waiting.add(id);
    items.push({ id, source: "entry", kind: b.kind || "activity", kind_label: kind?.label ?? "Activity",
      title: b.title || (b.kind === "visit" ? "Customer visit" : "New item"), customer_code: b.customer_code, location: b.location,
      start: b.start || null, end: b.end || null, description: b.description || null, status: "planned", done: false, pending: true });
  }
  const sorted = items.map((it, i) => ({ it, i }))
    .sort((a, b) => (a.it.start || "99:99").localeCompare(b.it.start || "99:99") || a.i - b.i).map((x) => x.it);
  const hidden = (s: string) => s === "cancelled" || s === "skipped";
  const submitted = !!day.submitted_at || live.some((q) => submitMatch(q.path)?.[1] === day.date);
  return { items: sorted, submitted, waiting, done: sorted.filter((i) => i.done && !hidden(i.status)).length };
}

/** True when a submit for this date is queued. */
export function submitQueued(queued: Queued[], date: string): boolean {
  return queued.some((q) => q.status !== "parked" && submitMatch(q.path)?.[1] === date);
}

/** Items that count in the review: not cancelled or skipped. */
export function reviewItems(items: PlanItem[]): PlanItem[] {
  return items.filter((i) => i.status !== "cancelled" && i.status !== "skipped");
}

/** Whether to ask "Plan your day first" before clock-in. */
export function shouldNudgePlan(mode: string | undefined, submittedAt: string | null | undefined, queuedSubmit: boolean): boolean {
  return mode === "nudge" && !submittedAt && !queuedSubmit;
}

/** The end-of-day lines that are still open. */
export function openEod(e: Eod | null | undefined): EodItem[] {
  return e && e.enabled ? e.items.filter((i) => !i.ok) : [];
}

export const timeRange = (it: Pick<PlanItem, "start" | "end">) => (it.start ? (it.end ? `${it.start} to ${it.end}` : it.start) : "Any time");
