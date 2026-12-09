// P11 Home feed helpers (Squadzip reference): pure functions so they are unit tested without a phone.

export type Tag = { slug: string; type: string; label: string };
export type Geo = { lat: number; lng: number; accuracy_m?: number | null; near?: string | null; place?: string | null; place_kind?: string | null; place_ref?: string | null } | null;
export type Post = {
  id: string; kind: string; at: string; title?: string | null; body?: string | null; visibility: string;
  actor: { id: string; name?: string; role?: string | null; department?: string | null };
  geo?: Geo; tags: Tag[]; comment_count: number; via?: string;
  report?: { label?: string; fields: { key: string; label: string; value: string | string[] }[] } | null;
  attachments?: { id: string; name?: string; content_type?: string }[];
  offline?: { captured_at?: string; received_at?: string; age_s?: number; flags?: string[] } | null; // P20: sent offline, delivered later
};

export const LOW_ACCURACY_M = 150;

const VERB: Record<string, string> = {
  story: "wrote a story", visit_checkin: "checked in", visit_report: "filed a visit report", clock: "",
  task: "completed a task", opp_stage: "moved a deal", expense: "filed an expense", ticket: "logged a ticket",
  after_work: "filed an after-work report", task_assigned: "assigned a task",
};

export const verb = (kind: string) => VERB[kind] ?? "";

export function initials(name?: string | null): string {
  return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
}

/** "Ayala Ave, Makati City · 28 m" (the server's place label), flagged when the fix is too vague to trust. */
export function whereLine(geo: Geo): { text: string; vague: boolean } | null {
  if (!geo) return null;
  // never "near the office": the server's label for the real point, else the coordinates
  const place = geo.place || `${geo.lat.toFixed(4)}, ${geo.lng.toFixed(4)}`;
  const acc = geo.accuracy_m != null ? Math.round(geo.accuracy_m) : null;
  const vague = acc != null && acc > LOW_ACCURACY_M;
  return { text: `${place}${acc != null ? ` · ${acc} m${vague ? ", vague fix" : ""}` : ""}`, vague };
}

export function timeAgo(iso: string, now = Date.now()): string {
  const s = (now - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

/** Tags to show under a post: linked records first, then activity tags not already written in the text. */
export function visibleTags(post: Post): Tag[] {
  const body = (post.body || "").toLowerCase();
  const linked = post.tags.filter((t) => t.type !== "activity");
  const activity = post.tags.filter((t) => t.type === "activity" && !body.includes(`#${t.label.toLowerCase()}`));
  return [...linked, ...activity];
}

/** The # word being typed at the end of the text, or null. */
export function hashQuery(text: string): string | null {
  const m = /(?:^|\s)#([A-Za-z0-9_]*)$/.exec(text);
  return m ? m[1] : null;
}

export function insertTag(text: string, label: string): string {
  return text.replace(/#([A-Za-z0-9_]*)$/, `#${label} `);
}

/** Squadzip's itinerary order: what is left to do first. */
export function orderItinerary<T extends { done: boolean }>(items: T[]): T[] {
  return [...items.filter((i) => !i.done), ...items.filter((i) => i.done)];
}

export function hhmm(iso?: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString("en-PH", { hour: "numeric", minute: "2-digit" });
}
