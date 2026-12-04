/**
 * Offline queue for field writes (MOB-05).
 *
 * Every write from the field screens goes through `submit()`: it is stored first (SQLite on phones), then sent in
 * order whenever the phone is online. Each item carries a client-made UUID sent as `Idempotency-Key`, so a write that
 * reached the server but whose answer was lost is never applied twice (the server replays its first answer).
 *
 * Outcomes per item:
 *  - sent:     the server accepted it (2xx, or a replay of one)
 *  - waiting:  no connection or a server error (5xx); retried with backoff
 *  - parked:   the server refused it (4xx). It stays visible on the Sync screen with the server's reason until the
 *              user retries or removes it; items queued after it for the same record wait behind it.
 */
import { ApiError, FilePart, Multipart, NetworkError, request, RequestOpts } from "./api";
import { dropFile, keepFile } from "./files";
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
};

type Transport = (path: string, opts?: RequestOpts) => Promise<{ data: any; status: number; replay: boolean }>;
type Listener = (items: OutboxItem[]) => void;

const KEY = "jb_outbox_v1";
const MAX_BACKOFF_MS = 5 * 60_000;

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

  constructor(private transport: Transport = request, private now: () => number = Date.now,
              private keep: (uri: string, name: string) => Promise<string> = keepFile,
              private drop: (uri: string) => Promise<void> = dropFile) {}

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
  pendingCount(): number { return this.items.filter((i) => i.status === "waiting" || i.status === "sending").length; }
  parkedCount(): number { return this.items.filter((i) => i.status === "parked").length; }

  /** Queue a write. Resolves when it was sent, parked, or (if `waitMs` passes first) left waiting. */
  async submit(input: { label: string; group?: string; method?: string; path: string; json?: unknown; form?: Multipart },
               waitMs = 15000): Promise<OutboxItem> {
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
      path: input.path, json: input.json, form, status: "waiting", attempts: 0, created_at: new Date(this.now()).toISOString() };
    this.items.push(item);
    await this.save();
    this.emit();
    const done = new Promise<OutboxItem>((resolve) => this.waiters.set(item.id, resolve));
    void this.flush();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const timeout = new Promise<OutboxItem>((resolve) => { timer = setTimeout(() => resolve({ ...item }), waitMs); });
    try {
      return await Promise.race([done, timeout]);
    } finally {
      clearTimeout(timer);
    }
  }

  /** Send everything that is due, in order. Safe to call often; one flush runs at a time. */
  flush(): Promise<void> {
    if (!this.flushing) this.flushing = this.run().finally(() => { this.flushing = null; });
    return this.flushing;
  }

  /** The next item to send. Items of one group (one record) go strictly in order: a later step never overtakes an
   *  earlier one that is parked or still waiting out its backoff. */
  private next(): OutboxItem | undefined {
    const seen = new Set<string>();
    for (const i of this.items) {
      if (i.status === "sent") continue;
      const head = !i.group || !seen.has(i.group);
      if (i.group) seen.add(i.group);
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

  private async loop() {
    for (;;) {
      const item = this.next();
      if (!item) return;
      item.status = "sending";
      item.attempts += 1;
      this.emit();
      try {
        const res = await this.transport(item.path, { method: item.method, json: item.json, form: item.form,
          headers: { "Idempotency-Key": item.id } });
        item.status = "sent";
        item.response = res.data;
        item.error = undefined;
        await this.cleanup(item);
      } catch (e) {
        if (e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429) {
          item.status = "parked";
          item.error = e.message;
        } else {
          item.status = "waiting";
          item.error = e instanceof NetworkError ? "Waiting for a connection" : (e as Error).message;
          item.next_at = this.now() + Math.min(MAX_BACKOFF_MS, 2000 * 2 ** Math.min(item.attempts, 8));
          await this.save();
          this.emit();
          this.settle(item);
          if (e instanceof NetworkError) return; // offline: stop until the next flush trigger
          continue;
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

  /** Try a parked or waiting item again now (same Idempotency-Key). */
  async retry(id: string) {
    const item = this.items.find((i) => i.id === id);
    if (!item) return;
    item.status = "waiting";
    item.next_at = undefined;
    await this.save();
    this.emit();
    await this.flush();
  }

  /** Drop an item the user no longer wants sent. */
  async remove(id: string) {
    const item = this.items.find((i) => i.id === id);
    if (!item || item.status === "sending") return;
    await this.cleanup(item);
    this.items = this.items.filter((i) => i.id !== id);
    await this.save();
    this.emit();
  }

  /** Forget everything (sign-out). */
  async clear() {
    for (const i of this.items) await this.cleanup(i);
    this.items = [];
    await this.save();
    this.emit();
  }
}

export const outbox = new Outbox();

/** Read with an offline fallback: the last good answer is kept per path. */
export async function cachedGet<T = any>(path: string): Promise<{ data: T; stale: boolean }> {
  const key = `jb_cache:${path}`;
  try {
    const { data } = await request<T>(path);
    await storage.set(key, JSON.stringify(data));
    return { data, stale: false };
  } catch (e) {
    if (e instanceof NetworkError) {
      const raw = await storage.get(key);
      if (raw) return { data: JSON.parse(raw) as T, stale: true };
    }
    throw e;
  }
}
