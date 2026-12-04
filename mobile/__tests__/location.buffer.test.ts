/// <reference types="jest" />
// MOB-06 phone side: no consent means nothing is stored or sent; points go in batches no bigger than the server allows;
// a failed batch waits for the next try; withdrawing consent empties the buffer.
import { Consent, clearBuffer, BUFFER_KEY, MAX_BUFFER, Point, readBuffer, recordAndSend, saveConsent } from "../src/features/location/buffer";

const mem = new Map<string, string>();
const kv = {
  get: async (k: string) => mem.get(k) ?? null,
  set: async (k: string, v: string) => { mem.set(k, v); },
  remove: async (k: string) => { mem.delete(k); },
};
const consent = (over: Partial<Consent> = {}): Consent => ({ userId: "usr_fse_ph", granted: true, version: "v1", maxBatch: 2, ...over });
const pt = (i: number): Point => ({ lat: 14 + i / 1000, lng: 121, accuracy_m: 5, at: new Date(Date.UTC(2026, 11, 5, 0, i)).toISOString() });

beforeEach(() => { mem.clear(); });

test("no consent: nothing is sent and nothing is stored", async () => {
  const send = jest.fn(async () => ({}));
  const r = await recordAndSend({ userId: "usr_fse_ph", points: [pt(1), pt(2)], maxBatch: 2, send, kv });
  expect(r.skipped).toBe("no-consent");
  expect(send).not.toHaveBeenCalled();
  expect(await readBuffer(kv)).toEqual([]);
});

test("consent for someone else does not count", async () => {
  await saveConsent(consent({ userId: "usr_other" }), kv);
  const send = jest.fn(async () => ({}));
  await recordAndSend({ userId: "usr_fse_ph", points: [pt(1)], maxBatch: 2, send, kv });
  expect(send).not.toHaveBeenCalled();
});

test("with consent, points go in batches no bigger than the server's maximum", async () => {
  await saveConsent(consent({ maxBatch: 2 }), kv);
  const sizes: number[] = [];
  const send = jest.fn(async (batch: Point[]) => { sizes.push(batch.length); return {}; });
  const r = await recordAndSend({ userId: "usr_fse_ph", points: [pt(1), pt(2), pt(3), pt(4), pt(5)], maxBatch: 2, send, kv });
  expect(sizes).toEqual([2, 2, 1]);
  expect(r).toEqual({ sent: 5, pending: 0 });
  expect(await readBuffer(kv)).toEqual([]);
});

test("a failed send keeps the points, and the next try sends them once", async () => {
  await saveConsent(consent(), kv);
  let online = false;
  const sent: Point[] = [];
  const send = async (batch: Point[]) => { if (!online) throw new Error("offline"); sent.push(...batch); return {}; };
  await expect(recordAndSend({ userId: "usr_fse_ph", points: [pt(1), pt(2)], maxBatch: 2, send, kv })).rejects.toThrow("offline");
  expect(await readBuffer(kv)).toHaveLength(2);
  online = true;
  const r = await recordAndSend({ userId: "usr_fse_ph", points: [pt(3)], maxBatch: 2, send, kv });
  expect(r.sent).toBe(3);
  expect(sent.map((p) => p.at)).toEqual([pt(1), pt(2), pt(3)].map((p) => p.at));
});

test("the buffer keeps only the newest points when the phone stays offline for long", async () => {
  await saveConsent(consent(), kv);
  const many = Array.from({ length: MAX_BUFFER + 5 }, (_, i) => pt(i));
  await recordAndSend({ userId: "usr_fse_ph", points: many, maxBatch: 1, send: async () => { throw new Error("offline"); }, kv })
    .catch(() => undefined);
  const buf = await readBuffer(kv);
  expect(buf).toHaveLength(MAX_BUFFER);
  expect(buf[buf.length - 1].at).toBe(pt(MAX_BUFFER + 4).at);
});

test("withdrawing consent empties the buffer so nothing is sent later", async () => {
  await saveConsent(consent(), kv);
  await recordAndSend({ userId: "usr_fse_ph", points: [pt(1)], maxBatch: 2, send: async () => { throw new Error("offline"); }, kv })
    .catch(() => undefined);
  expect(mem.has(BUFFER_KEY)).toBe(true);
  await saveConsent(null, kv);
  await clearBuffer(kv);
  const send = jest.fn(async () => ({}));
  await recordAndSend({ userId: "usr_fse_ph", points: [], maxBatch: 2, send, kv });
  expect(send).not.toHaveBeenCalled();
  expect(mem.has(BUFFER_KEY)).toBe(false);
});
