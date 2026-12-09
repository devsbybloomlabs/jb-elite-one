/**
 * Offline queue for field writes (MOB-05).
 *
 * Every write from the field screens goes through `submit()`: it is stored first (SQLite on phones), then sent in
 * order whenever the phone is online. Each item carries a client-made UUID sent as `Idempotency-Key`, so a write that
 * reached the server but whose answer was lost is never applied twice (the server replays its first success).
 *
 * The queue belongs to the user who made it (`user_id` on each item). Only that user's live session sends it: when
 * the session expires (401) sending pauses and nothing is lost; signing in again as the same user carries on. Another
 * user can only sign in after the previous user's unsent items are discarded on purpose (lib/auth.tsx).
 *
 * Outcomes per item:
 *  - sent:     the server accepted it (2xx, or a replay of one)
 *  - waiting:  no connection, an expired session, or a server error (5xx); retried with backoff
 *  - parked:   the server refused it (4xx), it failed `MAX_FAILURES` times, or its photo is gone from the phone. It stays
 *              on the Sync screen with the reason until the user retries or removes it; items queued after it for the
 *              same record wait behind it. A 200 whose answer holds `conflict` (the write came too late to fit, e.g. the day
 *              was already closed) is parked the same way with the server's plain reason: the record is kept on the
 *              server, but the person must see why.
 *
 * Every write also carries `captured_at`, the time it was queued on the phone (P20), so the server records when it
 * happened and not when it arrived. Sent as a JSON field, or a multipart field for forms.
 *
 * A step can depend on an earlier one (`after`): its path holds `{id}`, filled from the earlier step's answer once that
 * is sent (an offline "create claim" followed by "submit it").
 */
import { ApiError, FilePart, Multipart, NetworkError, request, RequestOpts } from "./api";
import { dropFile, fileReadable, keepFile } from "./files";
import { storage } from "./storage";

export type OutboxItem = {
  id: string;            // also the Idempotency-Key
  label: string;         // what the user sees on the Sync screen
  group?: string;        // e.g. "visit:vis_123": later items in a group wait while an earlier one is parked
  method: string;
  path: string;
  json?: unknown;
  form?: Multipart;
  status: "waiting" | "sending" | "parked" | "sent";
  attempts: number;
  error?: string;
  created_at: string;
  next_at?: number;
  response?: unknown;
  failures?: number;     // server errors and timeouts in a row (not "offline"); parks the item at MAX_FAILURES
  user_id?: string;      // the user whose session queued it
  after?: string;        // an earlier item's id: its answer's `id` replaces `{id}` in `path`
  captured_at?: string;  // when the person did it (device time, ISO with offset); sent as `captured_at` so a late send keeps it
  conflict?: boolean;    // parked because the server accepted it but said it no longer fits (200 with `conflict`)
};

export type OutboxInput = { label: string; group?: string; method?: string; path: string; json?: unknown; form?: Multipart;
  after?: string; stamp?: boolean /* false: needs live server state (approvals, consent); no captured_at */ };

type Transport = (path: string, opts?: RequestOpts) => Promise<{ data: any; status: number; replay: boolean }>;
type Listener = (items: OutboxItem[]) => void;

const KEY = "jb_outbox_v1";
const MAX_BACKOFF_MS = 5 * 60_000;
export const MAX_FAILURES = 8;
export const SESSION_EXPIRED = "Sign in again to send this";
export const FILE_GONE = "The photo or recording for this is no longer on the phone. Remove it and add it again.";

/** The device time with its UTC offset, e.g. 2026-12-09T14:05:12+08:00 (the server needs the offset to place it). */
export function isoWithOffset(ms: number): string {
  const off = -new Date(ms).getTimezoneOffset();
  const p = (n: number) => String(Math.abs(n)).padStart(2, "0");
  const local = new Date(ms + off * 60_000).toISOString().slice(0, 19);
  return `${local}${off >= 0 ? "+" : "-"}${p(Math.trunc(Math.abs(off) / 60))}:${p(Math.abs(off) % 60)}`;
}

export function uuid(): string {
  const c = (globalThis as any).crypto;
  if (c?.randomUUID) return c.randomUUID();
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (ch) => {
    const r = (Math.random() * 16) | 0;
    return (ch === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export class Outbox {
  private items: OutboxItem[] = [];
  private loaded = false;
  private flushing: Promise<void> | null = null;
  private listeners = new Set<Listener>();
  private waiters = new Map<string, (item: OutboxItem) => void>();
  /** undefined: not tied to a session (tests); null: signed out; otherwise the signed-in user's id. */
  private owner: string | null | undefined = undefined;
  private active = true; // false while the session has expired

  constructor(private transport: Transport = request, private now: () => number = Date.now,
              private keep: (uri: string, name: string) => Promise<string> = keepFile,
              private drop: (uri: string) => Promise<void> = dropFile,
              private readable: (uri: string) => Promise<boolean> = fileReadable) {}

  async load() {
    if (this.loaded) return;
    const raw = await storage.get(KEY);
    this.items = raw ? (JSON.parse(raw) as OutboxItem[]).map((i) => (i.status === "sending" ? { ...i, status: "waiting" } : i)) : [];
    this.loaded = true;
    this.emit();
  }

  private async save() {
    await storage.set(KEY, JSON.stringify(this.items.filter((i) => i.status !== "sent")));
  }

  private emit() {
    const snap = this.list();
    this.listeners.forEach((l) => l(snap));
  }

  subscribe(fn: Listener) {
    this.listeners.add(fn);
    fn(this.list());
    return () => { this.listeners.delete(fn); };
  }

  list(): OutboxItem[] { return this.items.filter((i) => i.status !== "sent").map((i) => ({ ...i })); }
  /** One item, including one already sent in this session (its answer is in `response`). */
  get(id: string): OutboxItem | undefined { const i = this.items.find((x) => x.id === id); return i ? { ...i } : undefined; }
  pendingCount(): number { return this.items.filter((i) => i.status === "waiting" || i.status === "sending").length; }
  parkedCount(): number { return this.items.filter((i) => i.status === "parked").length; }

  // ---- session binding ----------------------------------------------------------------------------------------------

  /** Sign-in (or a restored session): this user's items send from now on. Items from an older build adopt the user. */
  async bind(userId: string) {
    await this.load();
    this.owner = userId;
    this.active = true;
    let changed = false;
    for (const i of this.items) if (!i.user_id) { i.user_id = userId; changed = true; }
    if (changed) await this.save();
    this.emit();
    void this.flush();
  }

  /** Signed out or not known yet: nothing is sent. */
  unbind() { this.owner = null; this.active = false; }

  /** The session expired (401): stop sending, keep everything. */
  pause() { this.active = false; this.emit(); }

  get paused() { return this.owner !== undefined && (!this.active || !this.owner); }

  /** Unsent items that belong to someone other than `userId` (a different person signing in on this phone). */
  async othersCount(userId: string): Promise<number> {
    await this.load();
    return this.items.filter((i) => i.status !== "sent" && !!i.user_id && i.user_id !== userId).length;
  }

  /** Unsent items, whoever queued them. */
  async unsentCount(): Promise<number> {
    await this.load();
    return this.list().length;
  }

  // ---- queueing -----------------------------------------------------------------------------------------------------

  /** Store a write without waiting for it. */
  async enqueue(input: OutboxInput): Promise<OutboxItem> {
    await this.load();
    let form = input.form;
    if (form) {
      form = { ...form };
      for (const [k, v] of Object.entries(form)) {
        if (v && typeof v === "object" && "uri" in v) {
          const f = v as FilePart;
          form[k] = { ...f, uri: await this.keep(f.uri, f.name) };
        }
      }
    }
    const item: OutboxItem = { id: uuid(), label: input.label, group: input.group, method: input.method || "POST",
      path: input.path, json: input.json, form, status: "waiting", attempts: 0, created_at: new Date(this.now()).toISOString(),
      user_id: this.owner || undefined, after: input.after,
      captured_at: input.stamp === false ? undefined : isoWithOffset(this.now()) };
    this.items.push(item);
    await this.save();
    this.emit();
    return { ...item };
  }

  /** Resolves when the item was sent, parked, or (if `waitMs` passes first) left waiting. */
  async wait(id: string, waitMs = 15000): Promise<OutboxItem> {
    const now = this.items.find((i) => i.id === id);
    if (!now) throw new Error("Not in the queue");
    if (now.status === "sent" || now.status === "parked") return { ...now };
    const done = new Promise<OutboxItem>((resolve) => this.waiters.set(id, resolve));
    void this.flush();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const timeout = new Promise<OutboxItem>((resolve) => { timer = setTimeout(() => resolve({ ...this.items.find((i) => i.id === id)! }), waitMs); });
    try {
      return await Promise.race([done, timeout]);
    } finally {
      clearTimeout(timer);
    }
  }

  /** Queue a write. Resolves when it was sent, parked, or (if `waitMs` passes first) left waiting. */
  async submit(input: OutboxInput, waitMs = 15000): Promise<OutboxItem> {
    const item = await this.enqueue(input);
    return this.wait(item.id, waitMs);
  }

  /** Send everything that is due, in order. Safe to call often; one flush runs at a time. */
  flush(): Promise<void> {
    if (!this.flushing) this.flushing = this.run().finally(() => { this.flushing = null; });
    return this.flushing;
  }

  /** The next item to send. Items of one group (one record) go strictly in order: a later step never overtakes an
   *  earlier one that is parked or still waiting out its backoff. Only the signed-in owner's items go. */
  private next(): OutboxItem | undefined {
    if (this.paused) return undefined;
    const seen = new Set<string>();
    for (const i of this.items) {
      if (i.status === "sent") continue;
      const head = !i.group || !seen.has(i.group);
      if (i.group) seen.add(i.group);
      if (this.owner && i.user_id && i.user_id !== this.owner) continue;
      if (i.after && this.items.some((p) => p.id === i.after && p.status !== "sent")) continue;
      if (head && i.status === "waiting" && (!i.next_at || i.next_at <= this.now())) return i;
    }
    return undefined;
  }

  /** Anyone awaiting submit() of an item that is not going out in this flush hears "waiting" now. */
  private settleWaiting() {
    for (const i of this.items) if (i.status === "waiting") this.settle(i);
  }

  private async run() {
    await this.load();
    try {
      await this.loop();
    } finally {
      this.settleWaiting();
    }
  }

  private park(item: OutboxItem, why: string) {
    item.status = "parked";
    item.error = why;
  }

  private async filesGone(item: OutboxItem): Promise<boolean> {
    for (const v of Object.values(item.form || {})) {
      if (v && typeof v === "object" && "uri" in v && !(await this.readable((v as FilePart).uri))) return true;
    }
    return false;
  }

  /** A step whose `after` was sent: fill `{id}` from that answer. */
  private resolveDependents(sent: OutboxItem) {
    const id = (sent.response as { id?: unknown } | null | undefined)?.id;
    for (const d of this.items) {
      if (d.after !== sent.id) continue;
      if (typeof id === "string" || typeof id === "number") {
        d.path = d.path.replace("{id}", encodeURIComponent(String(id)));
        d.after = undefined;
      } else {
        this.park(d, "The step this depends on did not return a record. Remove it and try again.");
      }
    }
  }

  /** The request body with `captured_at` added (a JSON object field, or a multipart field). */
  private body(item: OutboxItem): { json?: unknown; form?: Multipart } {
    const at = item.captured_at;
    if (!at) return { json: item.json, form: item.form };
    if (item.form) return { form: { ...item.form, captured_at: at } };
    if (item.json === undefined || item.json === null) return { json: { captured_at: at } };
    if (typeof item.json === "object" && !Array.isArray(item.json)) return { json: { captured_at: at, ...(item.json as object) } };
    return { json: item.json };
  }

  private async loop() {
    for (;;) {
      const item = this.next();
      if (!item) return;
      if (item.after) { // its earlier step is gone (removed): it can never be sent as it is
        this.park(item, "The step this depends on was removed. Remove this too and start again.");
        item.after = undefined;
        await this.save(); this.emit(); this.settle(item);
        continue;
      }
      if (await this.filesGone(item)) {
        this.park(item, FILE_GONE);
        await this.save(); this.emit(); this.settle(item);
        continue;
      }
      item.status = "sending";
      item.attempts += 1;
      this.emit();
      try {
        const res = await this.transport(item.path, { method: item.method, ...this.body(item),
          headers: { "Idempotency-Key": item.id } });
        item.response = res.data;
        const conflict = (res.data as { conflict?: unknown } | null | undefined)?.conflict;
        if (conflict) {
          // accepted, but it no longer fits: the server keeps the record, the person sees why on the Sync screen
          item.conflict = true;
          this.park(item, typeof conflict === "string" ? conflict : "This no longer fits the record as it is now. Remove it.");
          await this.cleanup(item);
        } else {
          item.status = "sent";
          item.error = undefined;
          this.resolveDependents(item);
          await this.cleanup(item);
        }
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          // the session expired: keep the item exactly as it was and stop until the same user signs in again
          item.status = "waiting";
          item.attempts -= 1;
          item.error = SESSION_EXPIRED;
          this.active = false;
          await this.save();
          this.emit();
          this.settle(item);
          return;
        }
        if (e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429) {
          this.park(item, e.message);
        } else {
          const offline = e instanceof NetworkError;
          if (!offline) item.failures = (item.failures || 0) + 1;
          if ((item.failures || 0) >= MAX_FAILURES) {
            this.park(item, `Tried ${item.failures} times without success (${(e as Error).message}). Try again later or remove it.`);
          } else {
            item.status = "waiting";
            item.error = offline ? "Waiting for a connection" : (e as Error).message;
            item.next_at = this.now() + Math.min(MAX_BACKOFF_MS, 2000 * 2 ** Math.min(item.attempts, 8));
            await this.save();
            this.emit();
            this.settle(item);
            if (offline) return; // offline: stop until the next flush trigger
            continue;
          }
        }
      }
      await this.save();
      this.emit();
      this.settle(item);
    }
  }

  private settle(item: OutboxItem) {
    const w = this.waiters.get(item.id);
    if (w && item.status !== "sending") {
      this.waiters.delete(item.id);
      w({ ...item });
    }
  }

  private async cleanup(item: OutboxItem) {
    for (const v of Object.values(item.form || {})) {
      if (v && typeof v === "object" && "uri" in v) await this.drop((v as FilePart).uri);
    }
  }

  /** "Sync now": everything waiting goes now, without waiting out its backoff. */
  async syncNow() {
    await this.load();
    for (const i of this.items) if (i.status === "waiting") i.next_at = undefined;
    await this.flush();
  }

  /** Try a parked or waiting item again now (same Idempotency-Key: the server keeps only successes). */
  async retry(id: string) {
    const item = this.items.find((i) => i.id === id);
    if (!item || item.status === "sending" || item.status === "sent" || item.conflict) return; // a conflict is already on the server: only Remove
    item.status = "waiting";
    item.next_at = undefined;
    item.failures = 0;
    await this.save();
    this.emit();
    await this.flush();
  }

  /** Drop an item the user no longer wants sent (anything not being sent right now), with any step that depends on it. */
  async remove(id: string) {
    const item = this.items.find((i) => i.id === id);
    if (!item || item.status === "sending") return;
    const gone = new Set([id]);
    for (let grew = true; grew;) {
      grew = false;
      for (const i of this.items) if (i.after && gone.has(i.after) && !gone.has(i.id) && i.status !== "sending") { gone.add(i.id); grew = true; }
    }
    for (const i of this.items) if (gone.has(i.id)) await this.cleanup(i);
    this.items = this.items.filter((i) => !gone.has(i.id));
    await this.save();
    this.emit();
  }

  /** Forget everything (an explicit sign-out, or discarding another user's unsent items). */
  async clear() {
    await this.load();
    for (const i of this.items) await this.cleanup(i);
    this.items = [];
    await this.save();
    this.emit();
  }
}

export const outbox = new Outbox();
outbox.unbind(); // nothing is sent until a session binds the queue to its user (lib/auth.tsx)

export { cachedGet } from "./cache";
