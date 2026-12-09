/// <reference types="jest" />
// MOB-05 offline queue: order, idempotency keys, parking on refusals, retry after reconnect, file clean-up.
import { ApiError, NetworkError } from "../src/lib/api";
import { FILE_GONE, MAX_FAILURES, Outbox, SESSION_EXPIRED } from "../src/lib/outbox";

jest.mock("../src/lib/storage", () => {
  const mem = new Map<string, string>();
  return { storage: { get: async (k: string) => mem.get(k) ?? null, set: async (k: string, v: string) => { mem.set(k, v); },
    remove: async (k: string) => { mem.delete(k); }, _mem: mem } };
});
jest.mock("../src/lib/files", () => ({ keepFile: async (uri: string) => `kept:${uri}`, dropFile: async () => {}, fileReadable: async () => true }));

const ok = (data: unknown = { ok: true }) => ({ data, status: 200, replay: false });

function setup(handler: (path: string, opts: any) => Promise<any>, readable: (uri: string) => Promise<boolean> = async () => true) {
  const calls: { path: string; key: string; opts: any }[] = [];
  const dropped: string[] = [];
  let t = 1_000_000;
  const box = new Outbox(async (path, opts: any) => { calls.push({ path, key: opts.headers["Idempotency-Key"], opts }); return handler(path, opts); },
    () => t, async (uri) => `kept:${uri}`, async (uri) => { dropped.push(uri); }, readable);
  return { box, calls, dropped, advance: (ms: number) => { t += ms; } };
}

beforeEach(() => { (require("../src/lib/storage").storage._mem as Map<string, string>).clear(); });

test("sends in order with a unique Idempotency-Key per item", async () => {
  const { box, calls } = setup(async () => ok());
  const a = await box.submit({ label: "A", path: "/a" });
  const b = await box.submit({ label: "B", path: "/b" });
  expect(a.status).toBe("sent");
  expect(b.status).toBe("sent");
  expect(calls.map((c) => c.path)).toEqual(["/a", "/b"]);
  expect(calls[0].key).not.toEqual(calls[1].key);
  expect(box.list()).toHaveLength(0);
});

test("offline: item waits, then goes once with the same key when back online", async () => {
  let online = false;
  const { box, calls, advance } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  const r = await box.submit({ label: "Notes", path: "/notes", json: { notes: "x" } });
  expect(r.status).toBe("waiting");
  expect(box.pendingCount()).toBe(1);
  online = true;
  advance(10 * 60_000);
  await box.flush();
  expect(box.pendingCount()).toBe(0);
  expect(calls).toHaveLength(2);
  expect(calls[0].key).toBe(calls[1].key); // a replay of the same write, so the server applies it once
});

test("a refusal parks the item and blocks later items for the same record only", async () => {
  const { box, calls } = setup(async (path) => { if (path === "/v1/check-in") throw new ApiError(409, "Visit is not planned"); return ok(); });
  const first = await box.submit({ label: "Check in", group: "visit:v1", path: "/v1/check-in" });
  expect(first.status).toBe("parked");
  expect(first.error).toBe("Visit is not planned");
  await box.submit({ label: "Notes v1", group: "visit:v1", path: "/v1/notes" }, 50);
  const other = await box.submit({ label: "Notes v2", group: "visit:v2", path: "/v2/notes" });
  expect(other.status).toBe("sent");
  expect(calls.map((c) => c.path)).toEqual(["/v1/check-in", "/v2/notes"]);
  expect(box.parkedCount()).toBe(1);
  await box.remove(first.id);
  await box.flush();
  expect(calls.map((c) => c.path)).toContain("/v1/notes");
});

test("server errors are retried with backoff, not parked", async () => {
  let fail = true;
  const { box, advance } = setup(async () => { if (fail) throw new ApiError(503, "Busy"); return ok(); });
  const r = await box.submit({ label: "Report", path: "/report" }, 100);
  expect(["waiting", "sending"]).toContain(r.status);
  fail = false;
  advance(10 * 60_000);
  await box.flush();
  expect(box.list()).toHaveLength(0);
});

test("files are kept for the queue and removed after upload; the queue survives a restart", async () => {
  let online = false;
  const { box, calls, dropped } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  await box.submit({ label: "Photo", path: "/photo", form: { photo: { uri: "file:///cam/1.jpg", name: "1.jpg", type: "image/jpeg" }, lat: 1 } });
  // a new Outbox over the same storage (app restarted) still has it
  const again = new Outbox(async (p, o: any) => { calls.push({ path: p, key: o.headers["Idempotency-Key"], opts: o }); return ok(); },
    Date.now, async (u) => u, async (u) => { dropped.push(u); });
  await again.load();
  expect(again.pendingCount()).toBe(1);
  online = true;
  await again.flush();
  expect(calls.at(-1)!.opts.form.photo.uri).toBe("kept:file:///cam/1.jpg");
  expect(dropped).toEqual(["kept:file:///cam/1.jpg"]);
});

test("steps for one record never overtake each other, even when the first is backing off", async () => {
  let online = false;
  const { box, calls, advance } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  const a = await box.submit({ label: "En route", group: "wo:1", path: "/wo/1/en-route" });
  const b = await box.submit({ label: "Check in", group: "wo:1", path: "/wo/1/check-in" }, 50);
  expect(a.status).toBe("waiting");
  expect(b.status).toBe("waiting"); // answered at once, not after the wait timeout
  expect(calls.map((c) => c.path)).toEqual(["/wo/1/en-route"]); // check-in did not jump ahead while offline
  online = true;
  advance(10 * 60_000);
  await box.flush();
  expect(calls.map((c) => c.path).slice(1)).toEqual(["/wo/1/en-route", "/wo/1/check-in"]);
});

// ---- session binding (QA blocker: an expired session must never lose the queue) ----

test("a 401 pauses sending and keeps the item; the same user signing in again sends it with the same key", async () => {
  let expired = true;
  const { box, calls } = setup(async () => { if (expired) throw new ApiError(401, "Not signed in"); return ok(); });
  await box.bind("u1");
  const r = await box.submit({ label: "Notes", path: "/notes" });
  expect(r.status).toBe("waiting");
  expect(r.error).toBe(SESSION_EXPIRED);
  expect(box.paused).toBe(true);
  await box.flush(); // nothing goes while paused
  expect(calls).toHaveLength(1);
  expired = false;
  await box.bind("u1");
  await box.flush();
  expect(box.list()).toHaveLength(0);
  expect(calls[1].key).toBe(calls[0].key);
});

test("items belong to the user who queued them: another user's session never sends them", async () => {
  const { box, calls } = setup(async () => { throw new NetworkError("offline"); });
  await box.bind("u1");
  await box.submit({ label: "Mine", path: "/u1" });
  box.pause();
  expect(await box.othersCount("u2")).toBe(1);
  expect(await box.othersCount("u1")).toBe(0);
  const before = calls.length;
  await box.bind("u2");
  await box.flush();
  expect(calls).toHaveLength(before);
  await box.clear(); // discarded on purpose
  expect(await box.othersCount("u2")).toBe(0);
});

test("signed out (unbound) sends nothing", async () => {
  const { box, calls } = setup(async () => ok());
  box.unbind();
  const r = await box.submit({ label: "A", path: "/a" }, 50);
  expect(r.status).toBe("waiting");
  expect(calls).toHaveLength(0);
});

// ---- MOB-05: items that can never go ----

test("any waiting item can be removed", async () => {
  const { box } = setup(async () => { throw new NetworkError("offline"); });
  const r = await box.submit({ label: "A", path: "/a" });
  expect(r.status).toBe("waiting");
  await box.remove(r.id);
  expect(box.list()).toHaveLength(0);
});

test(`an item that keeps failing is parked after ${MAX_FAILURES} tries`, async () => {
  const { box, advance } = setup(async () => { throw new ApiError(500, "Internal error"); });
  const r = await box.submit({ label: "A", path: "/a" }, 50);
  for (let n = 0; n < MAX_FAILURES + 2; n += 1) { advance(10 * 60_000); await box.flush(); }
  const [item] = box.list();
  expect(item.status).toBe("parked");
  expect(item.error).toMatch(/Tried 8 times/);
  expect(item.id).toBe(r.id);
});

test("an item whose photo is gone from the phone is parked with a clear message", async () => {
  const { box, calls } = setup(async () => ok(), async () => false);
  const r = await box.submit({ label: "Photo", path: "/photo", form: { photo: { uri: "blob:x", name: "p.jpg", type: "image/jpeg" } } });
  expect(r.status).toBe("parked");
  expect(r.error).toBe(FILE_GONE);
  expect(calls).toHaveLength(0);
});

// ---- dependent steps (offline "Submit claim") ----

test("a dependent step is sent after its earlier step, with the created id in its path", async () => {
  let online = false;
  const { box, calls, advance } = setup(async (path) => {
    if (!online) throw new NetworkError("offline");
    return ok(path === "/claims" ? { id: "exp_9" } : { status: "submitted" });
  });
  const create = await box.enqueue({ label: "New claim", group: "g", path: "/claims", json: { a: 1 } });
  const submit = await box.submit({ label: "Submit claim", group: "g", path: "/claims/{id}/submit", after: create.id });
  expect(submit.status).toBe("waiting");
  online = true;
  advance(10 * 60_000);
  await box.flush();
  expect(calls.filter((c) => !!c.path).map((c) => c.path).slice(-2)).toEqual(["/claims", "/claims/exp_9/submit"]);
  expect(box.list()).toHaveLength(0);
  expect(box.get(create.id)?.response).toEqual({ id: "exp_9" });
});

test("removing a step removes the steps that depend on it", async () => {
  const { box } = setup(async () => { throw new NetworkError("offline"); });
  const create = await box.enqueue({ label: "New claim", group: "g", path: "/claims" });
  await box.enqueue({ label: "Submit claim", group: "g", path: "/claims/{id}/submit", after: create.id });
  await box.remove(create.id);
  expect(box.list()).toHaveLength(0);
});

// P20: every field write carries the time it was done, and a 200 with `conflict` parks instead of vanishing.
test("captured_at is stamped at enqueue and sent in JSON and multipart bodies, not on opt-out writes", async () => {
  let online = false;
  const { box, calls, advance } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  const a = await box.submit({ label: "Clock", path: "/clock", json: { action: "out" } }, 50);
  const b = await box.submit({ label: "Story", path: "/story", form: { body: "hi" } }, 50);
  const c = await box.submit({ label: "Approve", path: "/decide", json: { approve: true }, stamp: false }, 50);
  expect(a.captured_at).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$/);
  expect(c.captured_at).toBeUndefined();
  online = true;
  advance(60 * 60_000); // sent an hour later: still carries the time it was queued
  await box.flush();
  const sent = calls.slice(-3);
  expect(sent[0].opts.json).toEqual({ captured_at: a.captured_at, action: "out" });
  expect(sent[1].opts.form).toEqual({ body: "hi", captured_at: b.captured_at });
  expect(sent[2].opts.json).toEqual({ approve: true });
});

test("a 200 with a conflict parks the item with the reason and cannot be retried", async () => {
  const { box } = setup(async () => ok({ id: "x", conflict: "HR already closed your day" }));
  const r = await box.submit({ label: "Clock out", path: "/clock" });
  expect(r.status).toBe("parked");
  expect(r.error).toBe("HR already closed your day");
  expect(box.parkedCount()).toBe(1);
  await box.retry(r.id);
  expect(box.list()[0].status).toBe("parked");
});
