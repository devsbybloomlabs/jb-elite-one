// Background location, phone side (MOB-06): points wait in local storage until they are sent in batches of at most
// `maxBatch`. Nothing is recorded or sent without a local consent for the signed-in user, and withdrawing consent
// (or signing out) empties the buffer. Pure apart from the key-value store, which tests replace.
import { storage as defaultStorage } from "@/lib/storage";

export type Point = { lat: number; lng: number; accuracy_m: number | null; at: string };
export type Consent = { userId: string; granted: boolean; version: string; maxBatch: number };
export type KV = { get: (k: string) => Promise<string | null>; set: (k: string, v: string) => Promise<void>; remove: (k: string) => Promise<void> };

export const BUFFER_KEY = "jb_location_buffer_v1";
export const CONSENT_KEY = "jb_location_consent_v1";
export const MAX_BUFFER = 1000; // about a day of one-minute points; the oldest go first if the phone stays offline

const keyOf = (p: Point) => `${p.at}|${p.lat}|${p.lng}`;

export async function readConsent(kv: KV = defaultStorage): Promise<Consent | null> {
  const raw = await kv.get(CONSENT_KEY);
  return raw ? (JSON.parse(raw) as Consent) : null;
}

export async function saveConsent(c: Consent | null, kv: KV = defaultStorage): Promise<void> {
  if (c) await kv.set(CONSENT_KEY, JSON.stringify(c));
  else await kv.remove(CONSENT_KEY);
}

/** True only when this phone holds an agreed consent for this user. */
export async function hasConsent(userId: string, kv: KV = defaultStorage): Promise<boolean> {
  const c = await readConsent(kv);
  return !!c && c.granted && c.userId === userId;
}

export async function readBuffer(kv: KV = defaultStorage): Promise<Point[]> {
  const raw = await kv.get(BUFFER_KEY);
  if (!raw) return [];
  const parsed = JSON.parse(raw);
  return Array.isArray(parsed) ? (parsed as Point[]) : [];
}

async function writeBuffer(points: Point[], kv: KV) {
  if (points.length) await kv.set(BUFFER_KEY, JSON.stringify(points.slice(-MAX_BUFFER)));
  else await kv.remove(BUFFER_KEY);
}

export async function clearBuffer(kv: KV = defaultStorage): Promise<void> {
  await kv.remove(BUFFER_KEY);
}

// one buffer writer at a time: the background task and the app can both flush
let chain: Promise<unknown> = Promise.resolve();
function serial<T>(fn: () => Promise<T>): Promise<T> {
  const run = chain.then(fn, fn);
  chain = run.then(() => undefined, () => undefined);
  return run;
}

export type SendResult = { sent: number; pending: number; skipped?: "no-consent" };

/**
 * Store new points (only with consent), then send everything waiting in batches. A failed batch stays buffered and is
 * tried again next time. Without consent nothing is stored, nothing is sent, and any leftovers are cleared.
 */
export function recordAndSend(opts: {
  userId: string; points: Point[]; maxBatch: number; send: (batch: Point[]) => Promise<unknown>; kv?: KV;
}): Promise<SendResult> {
  const kv = opts.kv ?? defaultStorage;
  return serial(async () => {
    if (!(await hasConsent(opts.userId, kv))) {
      await clearBuffer(kv);
      return { sent: 0, pending: 0, skipped: "no-consent" as const };
    }
    if (opts.points.length) await writeBuffer([...(await readBuffer(kv)), ...opts.points], kv);
    const batchSize = Math.max(1, Math.floor(opts.maxBatch));
    let sent = 0;
    for (;;) {
      const buf = await readBuffer(kv);
      if (!buf.length) break;
      const batch = buf.slice(0, batchSize);
      await opts.send(batch); // throws when offline or refused: the points stay buffered
      const done = new Set(batch.map(keyOf));
      await writeBuffer((await readBuffer(kv)).filter((p) => !done.has(keyOf(p))), kv);
      sent += batch.length;
    }
    return { sent, pending: (await readBuffer(kv)).length };
  });
}
